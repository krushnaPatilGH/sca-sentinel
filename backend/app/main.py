from fastapi import FastAPI 

app = FastAPI(
    title="SCA Sentinel",
    description="software supply-chain security analysis",
    version="0.1.0"
)

@app.get("/health")
def health_check():
    return {
        "status" : "OK",
        "service" : "sca-sentinel-api"
    }