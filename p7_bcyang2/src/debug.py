from kafka import KafkaConsumer
import report_pb2

broker = 'localhost:9092'
consumer = KafkaConsumer(
    'temperatures',  
    bootstrap_servers=[broker],
    group_id='debug', 
    auto_offset_reset='latest' 
)

for msg in consumer:
    report = report_pb2.Report()
    report.ParseFromString(msg.value)
    
    print({'station_id': report.station_id, 'date': report.date, 'degrees': report.degrees, 'partition': msg.partition})
