# syntax=docker/dockerfile:1.7
# Spark image for the batch layer: Spark 4.3 (Hadoop client 3.5.0) + the S3A connector, baked in so a job
# never downloads jars at run time (no network needed during a demo).
# Build context = repository root:  docker compose --profile batch build spark
# Run a job:                         docker compose --profile batch run --rm spark normalize.py --verify
# Run the Spark tests:               docker compose --profile batch run --rm --entrypoint python3 spark -m pytest -q tests/platform
FROM apache/spark:4.3.0-python3

USER root
# Versions must match the Hadoop client inside the image (hadoop-client-api-3.5.0.jar) and the AWS SDK
# that hadoop-aws 3.5.0 was built against. Checksums: jars resolved by `--packages` on 2026-11-27.
ARG MAVEN=https://repo1.maven.org/maven2
ADD --checksum=sha256:66bd9eefb938b1a1657487324b63c13df2d8b17164a1dd24e0ef37b905bc5baa \
    ${MAVEN}/org/apache/hadoop/hadoop-aws/3.5.0/hadoop-aws-3.5.0.jar /opt/spark/jars/
ADD --checksum=sha256:db4b55f24ad1b4e70f17eb1717a4de76a8dadc5a27d764be7c44ff67b2c1c677 \
    ${MAVEN}/software/amazon/awssdk/bundle/2.35.4/bundle-2.35.4.jar /opt/spark/jars/
ADD --checksum=sha256:4959a9747cbb479c73c3ffbcd479bee5b014f8b2880994585a8693fb9d24675e \
    ${MAVEN}/software/amazon/s3/analyticsaccelerator/analyticsaccelerator-s3/1.3.1/analyticsaccelerator-s3-1.3.1.jar /opt/spark/jars/
ADD --checksum=sha256:5cd1894b99361be6c3521d8229f510e12cdc79c12b440c15d2762c498c3fbcff \
    ${MAVEN}/org/apache/spark/spark-hadoop-cloud_2.13/4.3.0/spark-hadoop-cloud_2.13-4.3.0.jar /opt/spark/jars/
# Kafka source for the speed layer (Structured Streaming): the jars `--packages
# org.apache.spark:spark-sql-kafka-0-10_2.13:4.3.0` resolves that the image does not have yet (2026-12-05).
ADD --checksum=sha256:3e458fbf575e8bcdb58f2f3b1a6c51b60e47a75c627f242bc6911fb04de6939b \
    ${MAVEN}/org/apache/spark/spark-sql-kafka-0-10_2.13/4.3.0/spark-sql-kafka-0-10_2.13-4.3.0.jar /opt/spark/jars/
ADD --checksum=sha256:e36eeca0a3950518567fa8d744e9948880fdc79a478baadad00e305d145d97c9 \
    ${MAVEN}/org/apache/spark/spark-token-provider-kafka-0-10_2.13/4.3.0/spark-token-provider-kafka-0-10_2.13-4.3.0.jar /opt/spark/jars/
ADD --checksum=sha256:014b4ef36884478a932641818b080c36a8f8e2e92dc771e800c9d2694f4f83d8 \
    ${MAVEN}/org/apache/kafka/kafka-clients/3.9.2/kafka-clients-3.9.2.jar /opt/spark/jars/
ADD --checksum=sha256:f77a5060d6936a9144023584232f9de3f2248f1abfe156e9d31795f18770674f \
    ${MAVEN}/org/apache/commons/commons-pool2/2.13.1/commons-pool2-2.13.1.jar /opt/spark/jars/
RUN chmod 644 /opt/spark/jars/*.jar \
 && python3 -m pip install --no-cache-dir pytest==9.2.0 redis==8.1.0 numpy==2.2.6
# numpy: pyspark.ml (Spark MLlib, forecast.py) imports it

# lets plain `python3` (pytest) import pyspark the way spark-submit does
ENV PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.9-src.zip
WORKDIR /opt/aq
COPY platform/spark/*.py ./
COPY tests/platform ./tests/platform
# /checkpoints: speed layer checkpoints (a named volume takes this owner on first mount)
RUN chown -R spark:spark /opt/aq && mkdir -p /checkpoints && chown spark:spark /checkpoints
USER spark
ENTRYPOINT ["/opt/spark/bin/spark-submit", "--master", "local[4]", "--driver-memory", "2g"]
CMD ["normalize.py", "--help"]
