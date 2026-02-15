FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y git curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install the CORRECT Apify package
RUN pip install --no-cache-dir apify

# Install your package
RUN pip install --no-cache-dir chunkhive==0.1.8

# Copy actor files
COPY . .

# Run the actor
CMD ["python", "main.py"]