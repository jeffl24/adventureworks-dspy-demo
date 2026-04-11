# UI Development Dockerfile
FROM node:18-alpine

WORKDIR /app

# Build arguments for API and Client host configuration
ARG API_HOST=http://localhost:8000
ARG CLIENT_HOST=http://localhost:5173

# Set as environment variables for use during build
ENV API_HOST=${API_HOST}
ENV CLIENT_HOST=${CLIENT_HOST}

# Copy source code
COPY . .
RUN npm install

# Build with the provided API_HOST and CLIENT_HOST
# Use build:docker which reads from environment variables instead of hardcoding
RUN npm run build:docker

# Expose the development server port
EXPOSE 5173

# Start the development server with host binding for Docker
# Use dev:docker which uses the ENV vars set from build args
CMD ["npm", "run", "dev:docker", "--", "--host", "0.0.0.0"]
