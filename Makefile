# Makefile for Sagent Project
# Simple build, test, and deployment automation

# Variables
BACKEND_DIR = agent
MCP_DIR = ocmcp
FRONTEND_DIR = frontend
IMAGE_NAME = sandmate
IMAGE_TAG = latest
TARGET_REGISTRY := quay.io
QUAY_USERNAME ?= ${QUAY_NAMESPACE}
SAGENT_IMAGE = $(TARGET_REGISTRY)/$(QUAY_USERNAME)/sandmate:$(IMAGE_TAG)
FRONTEND_IMAGE = $(TARGET_REGISTRY)/$(QUAY_USERNAME)/sandmate-frontend:$(IMAGE_TAG)
OCMCP_IMAGE = $(TARGET_REGISTRY)/$(QUAY_USERNAME)/sandmate-ocmcp:$(IMAGE_TAG)

# Backend targets
.PHONY: build-backend
build-backend:
	@echo "Building backend dependencies..."
	uv sync

.PHONY: run-backend
run-backend: build-backend
	@echo "Starting backend server locally..."
	cd $(BACKEND_DIR) && uv run uvicorn main:app --host 0.0.0.0 --port 8000 --reload


.PHONY: run-mcp
run-mcp: build-backend
	@echo "Starting MCP server locally..."
	cd $(MCP_DIR) && uv run main.py --reload


.PHONY: ruff
ruff: format-backend fix-backend lint-backend

.PHONY: lint-backend
lint-backend:
	@echo "Linting backend code..."
	uv run --group dev ruff check .

.PHONY: format-backend
format-backend:
	@echo "Formatting backend code..."
	uv run --group dev ruff format .

.PHONY: fix-backend
fix-backend:
	@echo "Fixing backend code issues..."
	uv run --group dev ruff check --fix .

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
	podman build -t $(SAGENT_IMAGE) -f $(BACKEND_DIR)/Dockerfile .

.PHONY: push-podman
push-podman: build-podman
	@echo "Pushing container image to registry..."
	podman push $(SAGENT_IMAGE)

.PHONY: build-frontend-podman
build-frontend-podman:
	@echo "Building frontend container image..."
	cd $(FRONTEND_DIR) && podman build -t $(FRONTEND_IMAGE) .

.PHONY: push-frontend-podman
push-frontend-podman: build-frontend-podman
	@echo "Pushing frontend container image to registry..."
	podman push $(FRONTEND_IMAGE)

.PHONY: build-ocmcp-podman
build-ocmcp-podman:
	@echo "Building ocmcp container image..."
	podman build -t $(OCMCP_IMAGE) -f $(MCP_DIR)/Dockerfile .

.PHONY: push-ocmcp-podman
push-ocmcp-podman: build-ocmcp-podman
	@echo "Pushing ocmcp container image to registry..."
	podman push $(OCMCP_IMAGE)

# Combined targets
.PHONY: build
build: build-backend build-frontend build-podman build-frontend-podman build-ocmcp-podman

# Deployment targets
.PHONY: deploy-backend
deploy-backend: push-podman
	@echo "Deploying to OpenShift cluster..."
	@echo "Make sure you are logged into your OpenShift cluster"
	cat deploy/deploy.yaml | SAGENT_IMAGE=${SAGENT_IMAGE} envsubst | oc apply -f -
	@echo "Restarting deployment to ensure latest image is used..."
	oc rollout restart deployment/sandmate-api

.PHONY: deploy-frontend
deploy-frontend: push-frontend-podman
	@echo "Deploying frontend to OpenShift cluster..."
	@echo "Make sure you are logged into your OpenShift cluster"
	cat deploy/frontend-deploy.yaml | FRONTEND_IMAGE=${FRONTEND_IMAGE} envsubst | oc apply -f -
	@echo "Restarting deployment to ensure latest image is used..."
	oc rollout restart deployment/sandmate-frontend

.PHONY: deploy-ocmcp
deploy-ocmcp: push-ocmcp-podman
	@echo "Deploying ocmcp to OpenShift cluster..."
	@echo "Make sure you are logged into your OpenShift cluster"
	cat deploy/ocmcp-deploy.yaml | OCMCP_IMAGE=${OCMCP_IMAGE} envsubst | oc apply -f -
	@echo "Restarting deployment to ensure latest image is used..."
	oc rollout restart deployment/sandmate-ocmcp

.PHONY: deploy
deploy: deploy-backend deploy-frontend deploy-ocmcp

# Utility targets
.PHONY: clean
clean:
	@echo "Cleaning build artifacts..."
	cd $(FRONTEND_DIR) && rm -rf dist node_modules
	cd $(BACKEND_DIR) && rm -rf .venv __pycache__ *.pyc
	podman rmi $(SAGENT_IMAGE) 2>/dev/null || true
	podman rmi $(FRONTEND_IMAGE) 2>/dev/null || true
	podman rmi $(OCMCP_IMAGE) 2>/dev/null || true
