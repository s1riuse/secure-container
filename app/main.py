from fastapi import FastAPI, HTTPException
from fastapi import Response
from prometheus_client import generate_latest, Counter, Histogram, Gauge, REGISTRY
import time
import random
from pydantic import BaseModel
from typing import Optional
import psutil

app = FastAPI(title="Secure Container")

vm_requests_total = Counter('vm_create_requests_total', 'Total requests', ['user_id', 'result'])
vm_create_duration = Histogram('vm_create_duration_seconds', 'Request duration')
disk_free_gauge = Gauge('disk_free_percent', 'Free disk space')
rate_limiter_blocked = Counter('rate_limiter_blocked_total', 'Blocked requests', ['user_id'])
disk_full_blocked = Counter('disk_full_blocked_total', 'Blocked by disk', [])

class CreateVMRequest(BaseModel):
    user_id: str
    vm_name: str
    cpu: Optional[int] = 1
    memory_mb: Optional[int] = 512

@app.get("/")
async def root():
    return {"status": "ok", "service": "secure-container"}

@app.post("/vm/create")
async def create_vm(request: CreateVMRequest):
    start_time = time.time()
    user_id = request.user_id
    
    free_percent = 100 - psutil.disk_usage('/').percent
    disk_free_gauge.set(free_percent)
    
    if free_percent < 10:
        disk_full_blocked.inc()
        vm_requests_total.labels(user_id=user_id, result="blocked_disk").inc()
        raise HTTPException(status_code=507, detail="Insufficient disk space")
    
    if random.random() < 0.3:
        rate_limiter_blocked.labels(user_id=user_id).inc()
        vm_requests_total.labels(user_id=user_id, result="blocked_rate").inc()
        raise HTTPException(status_code=429, detail="Rate limit exceeded")
    
    vm_requests_total.labels(user_id=user_id, result="success").inc()
    duration = time.time() - start_time
    vm_create_duration.observe(duration)
    
    return {"status": "success", "message": f"VM {request.vm_name} created"}

@app.get("/metrics")
async def metrics():
    free_percent = 100 - psutil.disk_usage('/').percent
    disk_free_gauge.set(free_percent)
    return Response(content=generate_latest(REGISTRY), media_type="text/plain")

@app.get("/health")
async def health():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)