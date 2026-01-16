#!/bin/bash

echo "Generating gRPC stubs..."
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. address_service.proto

echo "Building Docker images..."
docker build . -f Dockerfile.cache -t p2-cache
docker build . -f Dockerfile.dataset -t p2-dataset

echo "Bringing down existing containers..."
docker compose down

echo "Bringing up new containers in detached mode..."
docker compose up -d

echo "Deployment complete."
echo "Cache services available on ports 8081, 8082, 8083"
echo "Example: curl http://localhost:8081/addresses/90210/5"
