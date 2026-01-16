import grpc
from concurrent import futures
import station_pb2
import station_pb2_grpc
import os
from cassandra.cluster import Cluster
from cassandra.query import ConsistencyLevel
from pyspark.sql import SparkSession
from pyspark.sql.functions import substring, trim

class StationService(station_pb2_grpc.StationServicer):
    def __init__(self):
        # Connect to Cassandra cluster
        project = os.environ.get('PROJECT', 'p6')
        self.cluster = Cluster([f'{project}-db-1', f'{project}-db-2', f'{project}-db-3'])
        self.session = self.cluster.connect()
        
        # Drop and recreate the keyspace
        self.session.execute("DROP KEYSPACE IF EXISTS weather")
        self.session.execute("""
            CREATE KEYSPACE weather 
            WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 3}
        """)
        
        # Create the station_record type
        self.session.execute("""
            CREATE TYPE weather.station_record (
                tmin int,
                tmax int
            )
        """)
        
        # Create the stations table
        self.session.execute("""
            CREATE TABLE weather.stations (
                id text,
                date date,
                name text static,
                record station_record,
                PRIMARY KEY (id, date)
            ) WITH CLUSTERING ORDER BY (date ASC)
        """)
        
        # Create Spark session
        self.spark = SparkSession.builder.appName("p6").getOrCreate()
        
        # Load station data from ghcnd-stations.txt
        # According to the readme.txt:
        # ID: positions 1-11
        # LATITUDE: positions 13-20
        # LONGITUDE: positions 22-30
        # ELEVATION: positions 32-37
        # STATE: positions 39-40
        # NAME: positions 42-71
        df = self.spark.read.text("ghcnd-stations.txt")
        df = df.select(
            trim(substring(df.value, 1, 11)).alias("id"),
            trim(substring(df.value, 39, 2)).alias("state"),
            trim(substring(df.value, 42, 30)).alias("name")
        )
        
        # Filter for Wisconsin stations
        wi_stations = df.filter(df.state == "WI").collect()
        
        # Insert station data into Cassandra
        insert_stmt = self.session.prepare("""
            INSERT INTO weather.stations (id, name) VALUES (?, ?)
        """)
        
        for row in wi_stations:
            self.session.execute(insert_stmt, (row.id, row.name))
        
        # Prepare statements for RecordTemps and StationMax
        # RecordTemps: W=1 for high availability
        self.insert_temp_stmt = self.session.prepare("""
            INSERT INTO weather.stations (id, date, record) VALUES (?, ?, ?)
        """)
        self.insert_temp_stmt.consistency_level = ConsistencyLevel.ONE
        
        # StationMax: Strong profile (R=3, so R+W > RF: 3+1 > 3)
        self.select_max_strong = self.session.prepare("""
            SELECT max(record.tmax) as max_tmax FROM weather.stations WHERE id = ?
        """)
        self.select_max_strong.consistency_level = ConsistencyLevel.THREE
        
        # StationMax: Available profile (R=1 for fallback)
        self.select_max_available = self.session.prepare("""
            SELECT max(record.tmax) as max_tmax FROM weather.stations WHERE id = ?
        """)
        self.select_max_available.consistency_level = ConsistencyLevel.ONE

        # ============ Server Stated Successfully =============
        print("Server started") # Don't delete this line!


    def StationSchema(self, request, context):
        try:
            # Execute DESCRIBE TABLE query
            result = self.session.execute("DESCRIBE TABLE weather.stations")
            schema = result.one().create_statement
            return station_pb2.StationSchemaReply(schema=schema, error="")
        except Exception as e:
            return station_pb2.StationSchemaReply(schema="", error=str(e))


    def StationName(self, request, context):
        try:
            # Query for the station name
            result = self.session.execute(
                "SELECT name FROM weather.stations WHERE id = %s LIMIT 1",
                (request.station,)
            )
            row = result.one()
            if row and row.name:
                return station_pb2.StationNameReply(name=row.name, error="")
            else:
                return station_pb2.StationNameReply(name="", error="Station not found")
        except Exception as e:
            return station_pb2.StationNameReply(name="", error=str(e))


    def RecordTemps(self, request, context):
        from cassandra import Unavailable
        from cassandra.cluster import NoHostAvailable
        from datetime import datetime
        
        try:
            # Convert date string to date object
            date_obj = datetime.strptime(request.date, '%Y-%m-%d').date()
            
            # Create the record (UDT) - use tuple instead of dict for prepared statements
            record = (request.tmin, request.tmax)
            
            # Insert the temperature record using prepared statement with W=1
            self.session.execute(self.insert_temp_stmt, (request.station, date_obj, record))
            return station_pb2.RecordTempsReply(error="")
        except (Unavailable, NoHostAvailable):
            return station_pb2.RecordTempsReply(error="unavailable")
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            return station_pb2.RecordTempsReply(error=error_msg)


    def StationMax(self, request, context):
        from cassandra import Unavailable
        from cassandra.cluster import NoHostAvailable
        
        # Try strong consistency first (R=3)
        try:
            result = self.session.execute(self.select_max_strong, (request.station,))
            row = result.one()
            if row and row.max_tmax is not None:
                return station_pb2.StationMaxReply(tmax=row.max_tmax, error="")
            else:
                return station_pb2.StationMaxReply(tmax=-1, error="No data found")
        except (Unavailable, NoHostAvailable):
            # Fallback to available profile (R=1)
            try:
                result = self.session.execute(self.select_max_available, (request.station,))
                row = result.one()
                if row and row.max_tmax is not None:
                    return station_pb2.StationMaxReply(tmax=row.max_tmax, error="fallback_to_available")
                else:
                    return station_pb2.StationMaxReply(tmax=-1, error="No data found")
            except (Unavailable, NoHostAvailable):
                return station_pb2.StationMaxReply(tmax=-1, error="unavailable")
            except Exception as e:
                return station_pb2.StationMaxReply(tmax=-1, error=str(e))
        except Exception as e:
            return station_pb2.StationMaxReply(tmax=-1, error=str(e))


def serve():
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=9),
        options=[("grpc.so_reuseport", 0)],
    )
    station_pb2_grpc.add_StationServicer_to_server(StationService(), server)
    server.add_insecure_port('0.0.0.0:5440')
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    serve()

