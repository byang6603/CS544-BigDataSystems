import subprocess
import time
import pandas as pd
import matplotlib.pyplot as plt
import os

# County codes to test
COUNTY_CODES = [55001, 55003, 55027, 55059, 55133]

# Store times for analysis
create_times = []
reuse_times = []

# Ensure the outputs directory exists within the container
# This path corresponds to the mounted volume on the host.
os.makedirs("outputs", exist_ok=True)

print("Starting performance analysis...")

for county_code in COUNTY_CODES:
    print(f"\n--- Testing County Code: {county_code} ---")

    # Delete /partitions directory in HDFS to ensure fair testing for the 'create' operation
    # Use check=False as the directory might not exist on the first run or if already deleted.
    rm_command = ["docker", "exec", "p4-server-1", "hdfs", "dfs", "-rm", "-r", "hdfs://nn:9000/partitions/"]
    print(f"Executing HDFS cleanup: {' '.join(rm_command)}")
    subprocess.run(rm_command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("HDFS /partitions directory cleared (if it existed).")

    # Command for client.py CalcAvgLoan call within the p4-server-1 container
    client_command = ["docker", "exec", "p4-server-1", "python3", "client.py", "CalcAvgLoan", "-c", str(county_code)]

    # First call (partition creation)
    print("Performing first call (partition creation)...")
    start_time = time.monotonic()
    result = subprocess.run(client_command, check=True, capture_output=True, text=True)
    end_time = time.monotonic()
    create_time = end_time - start_time
    create_times.append(create_time)
    print(f"First call output: {result.stdout.strip()}")
    print(f"Create time: {create_time:.3f} seconds")

    # Second call (partition reuse)
    print("Performing second call (partition reuse)...")
    start_time = time.monotonic()
    result = subprocess.run(client_command, check=True, capture_output=True, text=True)
    end_time = time.monotonic()
    reuse_time = end_time - start_time
    reuse_times.append(reuse_time)
    print(f"Second call output: {result.stdout.strip()}")
    print(f"Reuse time: {reuse_time:.3f} seconds")

# Calculate averages
avg_create_time = sum(create_times) / len(create_times)
avg_reuse_time = sum(reuse_times) / len(reuse_times)

print(f"\nAverage Create Time: {avg_create_time:.3f} seconds")
print(f"Average Reuse Time: {avg_reuse_time:.3f} seconds")

# Generate performance_results.csv
results_data = {
    "operation": ["create", "reuse"],
    "time": [avg_create_time, avg_reuse_time]
}
results_df = pd.DataFrame(results_data)
csv_path = "outputs/performance_results.csv"
results_df.to_csv(csv_path, index=False)
print(f"Performance results saved to {csv_path}")

# Generate bar chart
operations = ["Create", "Reuse"]
times = [avg_create_time, avg_reuse_time]

plt.figure(figsize=(8, 6))
plt.bar(operations, times, color=['skyblue', 'lightcoral'])
plt.ylabel('Time (seconds)')
plt.title('Average Performance: Partition Create vs. Reuse')
plt.grid(axis='y', linestyle='--', alpha=0.7)
plt.savefig("outputs/performance_analysis.png")
print("Performance analysis chart saved to outputs/performance_analysis.png")

print("\nPerformance analysis complete.")
