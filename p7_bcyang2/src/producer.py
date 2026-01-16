import time
from kafka import KafkaAdminClient, KafkaProducer
from kafka.admin import NewTopic
from kafka.errors import UnknownTopicOrPartitionError, TopicAlreadyExistsError
import weather
import report_pb2

broker = 'localhost:9092'
admin_client = KafkaAdminClient(bootstrap_servers=[broker])

try:
    admin_client.delete_topics(["temperatures"])
    print("Deleted topics successfully")
except UnknownTopicOrPartitionError:
    print("Cannot delete topic/s (may not exist yet)")

time.sleep(3) 

try:
    admin_client.create_topics([
        NewTopic("temperatures", num_partitions=4, replication_factor=1)
    ])
except TopicAlreadyExistsError:
    print("Topic Already Exists!")

print("Topics:", admin_client.list_topics())

producer = KafkaProducer(
    bootstrap_servers=[broker],
    retries=10,  
    acks='all' 
)

for date, degrees, station_id in weather.get_next_weather(delay_sec=0.1):
    report = report_pb2.Report()
    report.date = date
    report.degrees = degrees
    report.station_id = station_id
    
    producer.send(
        "temperatures",
        key=station_id.encode('utf-8'),
        value=report.SerializeToString()
    )

