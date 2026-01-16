import sys
import json
import os
from kafka import KafkaConsumer, TopicPartition
import report_pb2

broker = 'localhost:9092'
topic = 'temperatures'

if len(sys.argv) < 2:
    print("Usage: python3 consumer.py <partition1> <partition2> ...", file=sys.stderr)
    sys.exit(1)

partitions = [int(p) for p in sys.argv[1:]]

consumer = KafkaConsumer(
    bootstrap_servers=[broker],
    auto_offset_reset='earliest',
    enable_auto_commit=True
)

topic_partitions = [TopicPartition(topic, p) for p in partitions]
consumer.assign(topic_partitions)

partition_stats = {}

def load_partition_data(partition):
    """Load existing partition data if it exists."""
    filename = f"/src/partition-{partition}.json"
    if os.path.exists(filename):
        with open(filename, 'r') as f:
            data = json.load(f)
            offset = data.pop("offset", 0)
            partition_stats[partition] = data
            return offset
    else:
        partition_stats[partition] = {}
        return 0

def write_partition_data(partition):
    """Write partition data atomically."""
    filename = f"/src/partition-{partition}.json"
    temp_filename = filename + ".tmp"
    
    tp = TopicPartition(topic, partition)
    offset = consumer.position(tp)
    
    data = {"offset": offset}
    data.update(partition_stats[partition])
    
    with open(temp_filename, 'w') as f:
        json.dump(data, f, indent=2)
    os.rename(temp_filename, filename)

def update_stats(partition, station_id, date, degrees):
    """Update statistics for a station."""
    if partition not in partition_stats:
        partition_stats[partition] = {}
    
    if station_id not in partition_stats[partition]:
        partition_stats[partition][station_id] = {
            "count": 0,
            "sum": 0.0,
            "avg": 0.0,
            "start": date,
            "end": date
        }
    
    stats = partition_stats[partition][station_id]
    stats["count"] += 1
    stats["sum"] += degrees
    stats["avg"] = stats["sum"] / stats["count"]
    
    if date < stats["start"]:
        stats["start"] = date
    if date > stats["end"]:
        stats["end"] = date

for partition in partitions:
    offset = load_partition_data(partition)
    tp = TopicPartition(topic, partition)
    consumer.seek(tp, offset)

batch_count = 0
try:
    for msg in consumer:
        report = report_pb2.Report()
        report.ParseFromString(msg.value)
        
        update_stats(msg.partition, report.station_id, report.date, report.degrees)
        
        batch_count += 1
        
        if batch_count % 10 == 0:
            for p in partitions:
                write_partition_data(p)

except KeyboardInterrupt:
    for p in partitions:
        write_partition_data(p)
    consumer.close()
