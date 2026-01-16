import grpc
import lender_pb2
import lender_pb2_grpc
from concurrent import futures
import time
import os
import subprocess
import pymysql
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.fs as fs
import requests
import json
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- HDFS Configuration ---
# The CLASSPATH needs to be set up correctly for PyArrow to connect to HDFS.
# This assumes HADOOP_HOME is set in the environment where this script runs,
# similar to how Dockerfile.namenode sets it.
# Check and set ARROW_LIBHDFS_DIR if not already present
if "ARROW_LIBHDFS_DIR" not in os.environ:
    # Common location for libhdfs.so in HDFS docker images, adjust if different
    os.environ["ARROW_LIBHDFS_DIR"] = "/usr/local/lib" 
    logging.info(f"Set ARROW_LIBHDFS_DIR to: {os.environ['ARROW_LIBHDFS_DIR']}")

# Attempt to determine HDFS CLASSPATH if not already set
if "CLASSPATH" not in os.environ:
    try:
        logging.info("Attempting to determine HDFS CLASSPATH using 'hdfs classpath --glob'...")
        # This command requires the 'hdfs' executable to be in the PATH and HADOOP_HOME configured.
        classpath = subprocess.check_output(["hdfs", "classpath", "--glob"], text=True).strip()
        os.environ["CLASSPATH"] = classpath
        logging.info(f"CLASSPATH set to: {classpath}")
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logging.error(f"Failed to set HDFS CLASSPATH. 'hdfs classpath --glob' command failed: {e}. HDFS operations might fail.")
    except Exception as e:
        logging.error(f"An unexpected error occurred while setting HDFS CLASSPATH: {e}. HDFS operations might fail.")
else:
    logging.info(f"CLASSPATH already set: {os.environ['CLASSPATH']}")


# --- MySQL connection parameters ---
MYSQL_HOST = "mysql"
MYSQL_DATABASE = "CS544"
MYSQL_PASSWORD = "abc"
MYSQL_USER = "root" # Assuming root user based on docker-compose.yml

# --- HDFS paths and settings ---
HDFS_MAIN_PATH = "/hdma-wi-2021.parquet"
HDFS_PARTITION_DIR = "/partitions"
HDFS_NAMENODE_HOST = "boss"
HDFS_NAMENODE_PORT = 9000 # Default HDFS port
HDFS_WEB_PORT = 9870 # Default WebHDFS port

# --- Constants for HDFS operations ---
DEFAULT_REPLICATION_FACTOR = 2
PARTITION_REPLICATION_FACTOR = 1
BLOCK_SIZE_1MB = 1 * 1024 * 1024 # 1MB

class LenderServicer(lender_pb2_grpc.LenderServicer):
    def __init__(self):
        # HDFS client will be initialized on demand or re-initialized if disconnected
        self._hdfs_client = None

    @property
    def hdfs_client(self):
        """Property to get an active HDFS client, re-connecting if necessary."""
        if self._hdfs_client is None:
            self._connect_to_hdfs()
        return self._hdfs_client

    def _connect_to_hdfs(self):
        """Initializes or re-initializes PyArrow HDFS client with retry logic."""
        max_retries = 15 # Increased retries as HDFS namenode might take longer to be fully ready
        for i in range(max_retries):
            try:
                self._hdfs_client = fs.HadoopFileSystem(
                    host=HDFS_NAMENODE_HOST,
                    port=HDFS_NAMENODE_PORT
                )
                logging.info(f"Successfully connected to HDFS: hdfs://{HDFS_NAMENODE_HOST}:{HDFS_NAMENODE_PORT}")
                return
            except Exception as e:
                logging.warning(f"Attempt {i+1}/{max_retries}: Failed to connect to HDFS. Retrying in 5 seconds... Error: {e}")
                time.sleep(5)
        logging.error("Failed to connect to HDFS after multiple retries.")
        raise ConnectionError("Could not connect to HDFS.")

    def _get_mysql_connection(self):
        """Establishes a MySQL connection with retry logic."""
        max_retries = 30
        for i in range(max_retries):
            try:
                conn = pymysql.connect(
                    host=MYSQL_HOST,
                    user=MYSQL_USER,
                    password=MYSQL_PASSWORD,
                    database=MYSQL_DATABASE
                )
                logging.info(f"Successfully connected to MySQL: {MYSQL_HOST}")
                return conn
            except pymysql.err.OperationalError as e:
                logging.warning(f"Attempt {i+1}/{max_retries}: Failed to connect to MySQL. Retrying in 5 seconds... Error: {e}")
                time.sleep(5)
        logging.error("Failed to connect to MySQL after multiple retries.")
        raise ConnectionError("Could not connect to MySQL.")

    def DbToHdfs(self, request, context):
        """Loads loan data from MySQL, filters it, and uploads to HDFS."""
        logging.info("DbToHdfs method called.")
        try:
            conn = self._get_mysql_connection()
            try:
                query = """
                            SELECT l.*, lt.loan_type_name
                            FROM loans l 
                            INNER JOIN loan_types lt ON l.loan_type_id = lt.id
                        """
                df = pd.read_sql(query, conn)
                logging.info(f"Fetched {len(df)} rows from MySQL.")

                # Filter rows where loan_amount are greater than 30,000 and less than 800,000
                filtered_df = df[(df['loan_amount'] > 30000) & (df['loan_amount'] < 800000)]
                logging.info(f"Filtered down to {len(filtered_df)} rows (loan_amount > 30k and < 800k).")

                if len(filtered_df) != 426716:
                    logging.warning(f"Filtered row count mismatch. Expected 426,716, got {len(filtered_df)}. This might indicate an issue with the query or data.")

                # Convert DataFrame to PyArrow Table WITHOUT pandas metadata
                table = pa.Table.from_pandas(filtered_df, preserve_index=False)

                # First, write to a temporary local file with proper settings
                temp_local_path = "/tmp/hdma-wi-2021.parquet"
                pq.write_table(
                    table, 
                    temp_local_path,
                    compression='snappy'
                )
                logging.info(f"Wrote temporary file to {temp_local_path}")

                # Use hdfs dfs -put with block size configuration to upload to HDFS
                try:
                    # Set HADOOP_CONF_DIR if not already set
                    if "HADOOP_CONF_DIR" not in os.environ:
                        os.environ["HADOOP_CONF_DIR"] = "/opt/hadoop/etc/hadoop"
                    
                    # Upload with 1MB block size using hdfs command
                    subprocess.run(
                        ["hdfs", "dfs", 
                        f"-Ddfs.blocksize={BLOCK_SIZE_1MB}", 
                        f"-Ddfs.replication={DEFAULT_REPLICATION_FACTOR}",
                        "-put", "-f", temp_local_path, f"hdfs://boss:9000{HDFS_MAIN_PATH}"],
                        check=True,
                        capture_output=True,
                        text=True
                    )
                    logging.info(f"Successfully uploaded data to HDFS at {HDFS_MAIN_PATH} with 1MB block size and 2x replication")
                    
                    # Clean up temporary file
                    os.remove(temp_local_path)
                    logging.info(f"Removed temporary file {temp_local_path}")
                    
                except subprocess.CalledProcessError as e:
                    logging.error(f"Failed to upload to HDFS: {e.stderr}")
                    raise
                
                return lender_pb2.StatusString(status="Success: Data uploaded to HDFS.")
            finally:
                conn.close()
        except ConnectionError as e:
            logging.error(f"DbToHdfs failed due to connection error: {e}")
            context.set_code(grpc.StatusCode.UNAVAILABLE)
            context.set_details(str(e))
            return lender_pb2.StatusString(error=str(e))
        except Exception as e:
            error_msg = f"An unexpected error occurred in DbToHdfs: {e}"
            logging.error(error_msg, exc_info=True)
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(f"Internal server error: {e}")
            return lender_pb2.StatusString(error=error_msg)

    def BlockLocations(self, request, context):
        """Gets block locations of a Parquet file from HDFS via WebHDFS API."""
        logging.info(f"BlockLocations method called for path: {request.path}")
        file_path = request.path
        if not file_path:
            error_msg = "File path cannot be empty."
            logging.error(error_msg)
            return lender_pb2.BlockLocationsResp(error=error_msg)

        webhdfs_url = f"http://{HDFS_NAMENODE_HOST}:{HDFS_WEB_PORT}/webhdfs/v1{file_path}?op=GETFILEBLOCKLOCATIONS"
        
        try:
            response = requests.get(webhdfs_url)
            response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
            data = response.json()

            block_entries = {}
            
            # Navigate the JSON structure to find block locations and datanode names
            block_locations_data = data.get("BlockLocations")
            if not block_locations_data:
                error_msg = f"BlockLocations not found in WebHDFS response for path: {file_path}. Response: {data}"
                logging.error(error_msg)
                return lender_pb2.BlockLocationsResp(block_entries={}, error=error_msg)
            
            block_locations = block_locations_data.get("BlockLocation", [])
            
            if not block_locations:
                logging.warning(f"No block locations found for file: {file_path}")
                return lender_pb2.BlockLocationsResp(block_entries={}, error="No block locations found for the specified file.")

            for block in block_locations:
                # The prompt example output like {'7eb74ce67e75': 15, ...} suggests container IDs.
                # Assuming the 'hosts' list in the WebHDFS response directly contains these specific short IDs.
                # If 'hosts' contained FQDNs like 'datanode1.example.com', a parsing step would be needed
                # to extract just the short name/ID if that's the desired format.
                for host in block.get("hosts", []):
                    # Use the hostname directly as the "datanode container ID"
                    block_entries[host] = block_entries.get(host, 0) + 1

            logging.info(f"Block locations for {file_path}: {block_entries}")
            return lender_pb2.BlockLocationsResp(block_entries=block_entries)

        except requests.exceptions.RequestException as e:
            error_msg = f"WebHDFS request failed for {file_path}: {e}"
            logging.error(error_msg, exc_info=True)
            context.set_code(grpc.StatusCode.UNAVAILABLE)
            context.set_details(error_msg)
            return lender_pb2.BlockLocationsResp(error=error_msg)
        except json.JSONDecodeError as e:
            # Catch JSON parsing errors if the WebHDFS response is not valid JSON
            error_msg = f"Failed to parse WebHDFS JSON response for {file_path}: {e}. Raw response (first 500 chars): {response.text[:500]}..."
            logging.error(error_msg, exc_info=True)
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(error_msg)
            return lender_pb2.BlockLocationsResp(error=error_msg)
        except Exception as e:
            error_msg = f"An unexpected error occurred in BlockLocations for {file_path}: {e}"
            logging.error(error_msg, exc_info=True)
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(error_msg)
            return lender_pb2.BlockLocationsResp(error=error_msg)


    def CalcAvgLoan(self, request, context):
        """Calculates the average loan amount for a given county code."""
        logging.info(f"CalcAvgLoan method called for county_code: {request.county_code}")
        county_code = request.county_code
        partition_path = f"{HDFS_PARTITION_DIR}/{county_code}.parquet"
        
        avg_loan = 0
        source = ""

        def _calculate_and_create_partition(current_source):
            """Helper to read, filter, calculate avg, and write partition.
            Returns (avg_loan, source)."""
            
            logging.info(f"Reading from {HDFS_MAIN_PATH} to {current_source} partition {partition_path}")
            
            # Ensure HDFS client is connected
            hdfs_client_local = self.hdfs_client

            # Read and filter from the main file using PyArrow filters for efficiency
            table = pq.read_table(
                HDFS_MAIN_PATH, 
                filesystem=hdfs_client_local,
                filters=[('county_code', '=', county_code)]
            )
            df = table.to_pandas()
            
            if df.empty:
                raise ValueError(f"No data found for county_code {county_code} in {HDFS_MAIN_PATH}.")

            calculated_avg_loan = int(df['loan_amount'].mean())

            # Ensure the partition directory exists using hdfs dfs command
            try:
                subprocess.run(
                    ["hdfs", "dfs", "-mkdir", "-p", f"hdfs://boss:9000{HDFS_PARTITION_DIR}"],
                    check=True,
                    capture_output=True,
                    text=True
                )
                logging.info(f"Created HDFS directory: {HDFS_PARTITION_DIR}")
            except subprocess.CalledProcessError as e:
                # Directory might already exist, which is fine
                if "File exists" not in e.stderr:
                    logging.warning(f"Failed to create directory {HDFS_PARTITION_DIR}: {e.stderr}")

            # Write the partition file to a temporary local file first
            temp_local_path = f"/tmp/{county_code}.parquet"
            pq.write_table(
                pa.Table.from_pandas(df, preserve_index=False), 
                temp_local_path,
                compression='snappy'
            )
            logging.info(f"Wrote temporary partition file to {temp_local_path}")

            # Upload to HDFS with 1x replication
            try:
                result = subprocess.run(
                    ["hdfs", "dfs", 
                    "-Ddfs.replication=1",
                    "-put", "-f", temp_local_path, f"hdfs://boss:9000{partition_path}"],
                    check=True,
                    capture_output=True,
                    text=True
                )
                logging.info(f"Successfully uploaded partition to {partition_path} with 1x replication")
                
                # Clean up temporary file
                os.remove(temp_local_path)
                logging.info(f"Removed temporary file {temp_local_path}")
                
            except subprocess.CalledProcessError as e:
                error_msg = f"Failed to upload partition to HDFS. Exit code: {e.returncode}. STDOUT: {e.stdout}. STDERR: {e.stderr}"
                logging.error(error_msg)
                raise Exception(error_msg)
            
            logging.info(f"Successfully {current_source}d partition {partition_path}")
            
            return calculated_avg_loan, current_source

        # Main logic: try to read existing partition first
        try:
            hdfs_client_local = self.hdfs_client
            
            # Try to read the partition file directly
            # This will raise FileNotFoundError if the file doesn't exist
            try:
                logging.info(f"Attempting to read existing partition: {partition_path}")
                table = pq.read_table(partition_path, filesystem=hdfs_client_local)
                df = table.to_pandas()
                
                if df.empty:
                    raise ValueError("Partition file is empty")
                
                avg_loan = int(df['loan_amount'].mean())
                source = "reuse"
                logging.info(f"Successfully reused existing partition {partition_path}. Avg loan: {avg_loan}")
                
            except FileNotFoundError:
                # File doesn't exist - this is the first time, so CREATE it
                logging.info(f"Partition {partition_path} does not exist. Creating...")
                avg_loan, source = _calculate_and_create_partition("create")
                
            except (OSError, pa.lib.ArrowIOError, pa.lib.ArrowException, pa.lib.ArrowInvalid) as e:
                # File exists but can't be read (corruption, DataNode failure, etc.) - RECREATE it
                logging.warning(f"Fault detected while reading partition {partition_path}. Recreating. Error: {e}")
                avg_loan, source = _calculate_and_create_partition("recreate")
                
            except ValueError as e:
                # File exists but is empty or invalid - RECREATE it
                logging.warning(f"Partition {partition_path} exists but is invalid. Recreating. Error: {e}")
                avg_loan, source = _calculate_and_create_partition("recreate")

        except Exception as e:
            error_msg = f"An unexpected error occurred in CalcAvgLoan for county {county_code}: {e}"
            logging.error(error_msg, exc_info=True)
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(error_msg)
            return lender_pb2.CalcAvgLoanResp(error=error_msg)
        
        return lender_pb2.CalcAvgLoanResp(avg_loan=avg_loan, source=source)


def serve():
    # Set max_workers appropriately for the expected load.
    # os.cpu_count() * 2 is a common heuristic, with a minimum of 10.
    max_workers = os.cpu_count() * 2 if os.cpu_count() else 10
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=max_workers))
    lender_pb2_grpc.add_LenderServicer_to_server(LenderServicer(), server)
    server.add_insecure_port('[::]:5000')
    server.start()
    logging.info("Lender gRPC server started on port 5000.")
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        logging.info("Server terminated by keyboard interrupt.")
        server.stop(0)
    except Exception as e:
        logging.error(f"Server terminated with an unexpected error: {e}", exc_info=True)
        server.stop(0)


if __name__ == '__main__':
    serve()
