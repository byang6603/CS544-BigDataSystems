import grpc
from concurrent import futures
import time
import gzip
import csv
from collections import defaultdict
import os

import property_lookup_pb2
import property_lookup_pb2_grpc

# Global variable to store loaded address data
ADDRESS_DATA = defaultdict(list)

def load_address_data(file_path="addresses.csv.gz"):
    """Loads address data from a gzipped CSV file into a global dictionary."""
    if not os.path.exists(file_path):
        print(f"Warning: Data file '{file_path}' not found. No address data loaded.")
        return

    print(f"Loading address data from {file_path}...")
    with gzip.open(file_path, 'rt') as gzfile:
        reader = csv.DictReader(gzfile)
        for row in reader:
            zipcode = row.get('ZipCode')
            if zipcode:
                address = row.get('Address', '')
                ADDRESS_DATA[zipcode].append(address)
    print(f"Loaded {sum(len(v) for v in ADDRESS_DATA.values())} addresses for {len(ADDRESS_DATA)} zipcodes.")


class PropertyLookupServicer(property_lookup_pb2_grpc.PropertyLookupServicer):
    def LookupByZip(self, request, context):
        print(f"Received request for zipcode: {request.zip}, limit: {request.limit}")
        
        zipcode_str = str(request.zip)
        addresses_for_zipcode = ADDRESS_DATA.get(zipcode_str, [])
        
        sorted_addresses = sorted(addresses_for_zipcode)

        # Return at most 'limit' addresses
        response_addresses = sorted_addresses[:request.limit]

        return property_lookup_pb2.PropertyLookupResponse(address=response_addresses)

def serve():
    load_address_data() # Load data when the server starts
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10), options=[("grpc.so_reuseport", 0)])
    property_lookup_pb2_grpc.add_PropertyLookupServicer_to_server(
        PropertyLookupServicer(), server
    )
    server.add_insecure_port('0.0.0.0:5000')
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    serve()
