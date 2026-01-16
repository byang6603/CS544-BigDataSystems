FROM p5-base
CMD ["bash", "-c", "${SPARK_HOME}/sbin/start-worker.sh spark://boss:7077 && tail -f /dev/null"]
