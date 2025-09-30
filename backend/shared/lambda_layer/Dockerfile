# Dockerfile for building Lambda layer with Linux-compatible packages
FROM public.ecr.aws/lambda/python:3.12

# Set working directory
WORKDIR /var/task

# Copy requirements file
COPY requirements.txt .

# Install dependencies to /opt/python (Lambda layer structure)
RUN pip install -r requirements.txt -t /opt/python --no-cache-dir

# Copy source code
COPY . /opt/python/backend/shared/

# Create the layer zip
RUN cd /opt && zip -r /tmp/layer.zip python/

# Command to extract the layer
CMD ["cp", "/tmp/layer.zip", "/output/"]