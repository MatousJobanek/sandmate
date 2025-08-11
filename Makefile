# Makefile for Sagent Project
# Simple build, test, and deployment automation

# Variables
BACKEND_DIR = .
FRONTEND_DIR = frontend
IMAGE_NAME = sagent
IMAGE_TAG = latest
REGISTRY = your-registry
FULL_IMAGE = $(REGISTRY)/$(IMAGE_NAME):$(IMAGE_TAG)

# Default target
.PHONY: help
help:
	@echo "Available targets:"
	@echo "  build-backend    - Build backend dependencies"
	@echo "  build-frontend   - Build frontend for production"
	@echo "  build-podman     - Build podman image"
	@echo "  build-all        - Build everything"
	@echo "  test-backend     - Test backend locally"
	@echo "  test-frontend    - Test frontend locally (dev server)"
	@echo "  test-all         - Run all local tests"
	@echo "  deploy-openshift - Deploy to OpenShift cluster"
	@echo "  clean            - Clean build artifacts"

# Backend targets
.PHONY: build-backend
build-backend:
	@echo "Building backend dependencies..."
	cd $(BACKEND_DIR) && uv sync

.PHONY: run-backend
run-backend: build-backend
	@echo "Starting backend server locally..."
	cd $(BACKEND_DIR) && uv run uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Frontend targets
.PHONY: build-frontend
build-frontend:
	@echo "Installing frontend dependencies..."
	cd $(FRONTEND_DIR) && npm install

.PHONY: run-frontend
run-frontend: build-frontend
	@echo "Starting frontend development server..."
	cd $(FRONTEND_DIR) && npm run dev

# podman targets
.PHONY: build-podman
build-podman:
	@echo "Building container image..."
	podman build -t $(IMAGE_NAME):$(IMAGE_TAG) .
	podman tag $(IMAGE_NAME):$(IMAGE_TAG) $(FULL_IMAGE)

.PHONY: push-podman
push-podman: build-podman
	@echo "Pushing container image to registry..."
	podman push $(FULL_IMAGE)

# Combined targets
.PHONY: build
build: build-backend build-frontend build-podman

# Deployment targets
.PHONY: deploy-backend
deploy-backend: push-podman
	@echo "Deploying to OpenShift cluster..."
	@echo "Make sure you are logged into your OpenShift cluster"
	oc apply -f deploy.yaml

# Utility targets
.PHONY: clean
clean:
	@echo "Cleaning build artifacts..."
	cd $(FRONTEND_DIR) && rm -rf dist node_modules
	cd $(BACKEND_DIR) && rm -rf .venv __pycache__ *.pyc
	podman rmi $(IMAGE_NAME):$(IMAGE_TAG) $(FULL_IMAGE) 2>/dev/null || true
