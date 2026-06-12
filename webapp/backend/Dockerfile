FROM python:3.11-slim

# Install the AWS Lambda Runtime Interface Client
RUN pip install --no-cache-dir awslambdaric

WORKDIR /app

# Install Python dependencies
COPY requirements-lambda.txt .
RUN pip install --no-cache-dir -r requirements-lambda.txt

# Copy application code preserving the package structure expected by imports
COPY . /app/webapp/backend/

# Create the webapp package init so Python treats it as a package
RUN touch /app/webapp/__init__.py

ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["webapp.backend.lambda_handler.handler"]
