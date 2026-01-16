import flask
from flask import Flask
import os
import grpc
import property_lookup_pb2
import property_lookup_pb2_grpc
import time
from collections import deque # For efficient LRU queue management

app = Flask("p2")

stubs = []
curr_server = 0

# LRU cache implementation
cache_entries = {} # {zipcode: [addresses]}
cache_order = deque() # deque of zipcodes, oldest at left, newest at right
cache_size = 3
MAX_CACHED_ADDRESSES_PER_ZIP = 8 # Each cache entry stores up to 8 addresses

def cache_get(zipcode):
    """
    Retrieves addresses for a given zipcode from the cache.
    If found, marks it as most recently used.
    """
    if zipcode in cache_entries:
        # Move to end to mark as most recently used
        cache_order.remove(zipcode)
        cache_order.append(zipcode)
        return cache_entries[zipcode]
    return None

def cache_put(zipcode, addresses):
    """
    Adds or updates addresses for a zipcode in the cache.
    Handles LRU eviction if cache is full.
    """
    # If already in cache, remove its old position in order
    if zipcode in cache_entries:
        cache_order.remove(zipcode)
    
    # Store up to MAX_CACHED_ADDRESSES_PER_ZIP addresses
    cache_entries[zipcode] = addresses[:MAX_CACHED_ADDRESSES_PER_ZIP]
    cache_order.append(zipcode)

    # Evict LRU if cache is full
    if len(cache_order) > cache_size:
        lru_zipcode = cache_order.popleft() # Remove oldest
        del cache_entries[lru_zipcode]

def grpc_init():
    global stubs

    project = os.environ.get("PROJECT", "default")

    dataset1_addr = f"{project}-dataset-1:5000"
    dataset2_addr = f"{project}-dataset-2:5000" 

    channel1 = grpc.insecure_channel(dataset1_addr)
    channel2 = grpc.insecure_channel(dataset2_addr) 

    stub1 = property_lookup_pb2_grpc.PropertyLookupStub(channel1)
    stub2 = property_lookup_pb2_grpc.PropertyLookupStub(channel2)

    stubs.append(stub1)
    stubs.append(stub2)

def request_with_retry(zipcode, limit, server_index):
    max_attempts = 5
    last_error = None

    for i in range(max_attempts):
        try:
            stub = stubs[server_index]
            request = property_lookup_pb2.PropertyLookupRequest(zip = zipcode, limit = limit)
            response = stub.LookupByZip(request)
            addresses = list(response.address) # Access the 'address' field, which is a repeated field
            return addresses, server_index, None
        except grpc.RpcError as e:
            last_error = e

            if i < max_attempts - 1:
                time.sleep(0.1)
                server_index = (server_index + 1) % 2 # Rotate server on retry

    error_msg = f"Failed request to datasets after {max_attempts} attempts, last error: {last_error}"
    return None, None, error_msg

@app.route("/lookup/<zipcode>")
def lookup(zipcode):
    zipcode = int(zipcode)
    limit = flask.request.args.get("limit", default=4, type=int)

    # 1. Try to get from cache
    if limit <= 8 and zipcode in cache_entries:
        cached_addresses = cache_get(zipcode)
        if cached_addresses:
            # Cache hit: return the requested amount
            return flask.jsonify({
                "addrs": cached_addresses[:limit],
                "source": "cache",
                "error": None
            })

    # 2. Cache miss: determine request limit for backend
    # If user requests <= 8, ask for 8 to fill cache. If > 8, ask for what user requested.
    backend_request_limit = max(limit, MAX_CACHED_ADDRESSES_PER_ZIP)

    global curr_server
    server_index = curr_server # Start with the current server
    curr_server = (curr_server + 1) % 2 # Update curr_server for the next request

    # Request from backend with retry logic
    addresses, source_server_index, error = request_with_retry(zipcode, backend_request_limit, server_index) 

    if error:
        return flask.jsonify({
            "addrs": [],
            "source": None,
            "error": error
        })
    else:
        # Cache the returned addresses (up to MAX_CACHED_ADDRESSES_PER_ZIP)
        cache_put(zipcode, addresses)

        # Return the exact amount requested by the user
        return flask.jsonify(
                {"addrs": addresses[:limit],
                 "source": f"{source_server_index + 1}",
                 "error": None
        })

def main():
    grpc_init()
    app.run("0.0.0.0", port=8080, debug=False, threaded=False)

if __name__ == "__main__":
    main()
