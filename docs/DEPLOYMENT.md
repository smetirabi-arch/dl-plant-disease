# Deployment guide: Docker Compose and Kubernetes

How the trained model is served as a scalable platform (web app + API behind an nginx gateway).
The project objective does not change: identify a plant disease from a leaf photo. Docker and Kubernetes are only the deployment layer (step 7 of the project).
Back to the [project README](../README.md).

```
                 http://localhost:8080
                          |
                  [ gateway: nginx ]            one public port
                    /            \
          /  (WebSocket)         /api/
              |                    |
        [ web: Streamlit ]   [ api: FastAPI + model ]  x N replicas
              |  calls API_URL        ^
              +-----------------------+
```

| Part | Image | Contains | Scales? |
|---|---|---|---|
| `gateway` | nginx | routing, WebSocket upgrade, `/api` prefix | 1 is enough |
| `web` | `Dockerfile.web` | Streamlit UI, **no TensorFlow**, no model (about 150 MB RAM) | needs sticky sessions |
| `api` | `Dockerfile.api` | TensorFlow, `plant_model.keras`, FastAPI (about 1 GB RAM) | **yes**, stateless |

## 0. Requirements

| You need | For | Notes |
|---|---|---|
| Git and a GitHub account | pushing the code, CI, Streamlit Cloud | |
| Python 3.12 | running and testing without Docker | optional |
| Docker Desktop (Windows: with WSL 2) | Compose and local Kubernetes | gives you `docker`, `docker compose` and `kubectl` |
| `kubectl` | Kubernetes | included with Docker Desktop. Otherwise install it separately |
| A local cluster | step 4 | Docker Desktop Kubernetes, **or** `kind`, **or** `minikube` |
| 8 GB RAM free for Docker | 2 to 3 API replicas | each replica uses about 1 GB; give Docker Desktop 6 to 8 GB (Settings > Resources) |
| Optional: Kindwise API key | second opinion button | leave empty to disable |

## 1. Project layout

```
app.py  backend.py  core.py  weather.py  second_opinion.py   web app and shared code
api.py                                                         REST API (/predict, /gradcam, /classes, /health)
model/                       your plant_model.keras + class_names.json
Dockerfile.api  Dockerfile.web  Dockerfile                    API image, web image, all-in-one image
requirements-api.txt  requirements-web.txt  requirements.txt  per-image and all-in-one dependencies
nginx/compose.conf           gateway config for Docker Compose
docker-compose.yml           gateway + web + api (scalable)
k8s/base/                    Kubernetes manifests (namespace, config, api, web, gateway, HPA, PDB)
k8s/overlays/local/          same manifests using locally built images
k8s/secret.example.yaml      optional Kindwise key
.github/workflows/ci.yml     tests, then builds and pushes the images to ghcr.io
tests/                       7 tests, including web app -> API end to end
```

## 2. Step 1: run without Docker (optional check)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt pytest httpx
pytest -q tests                      # 7 passed
streamlit run app.py                 # web app in "local mode": the model runs inside the app
uvicorn api:app --port 8000          # API, docs on http://localhost:8000/docs
```

## 3. Step 2: Docker Compose

```bash
docker compose up -d --build         # first build takes several minutes (TensorFlow)
docker compose ps                    # wait until api is "healthy" (the model needs 1 to 2 minutes)
```
Open **http://localhost:8080** (or the port you set in `.env`, for example 8081) (web app) and **http://localhost:8080/api/docs** (API documentation).

Scale the API and watch the load balancing:
```bash
docker compose up -d --scale api=3
docker compose ps
```
Linux/macOS: `for i in 1 2 3 4 5 6; do curl -s localhost:8080/api/health; echo; done`
Windows PowerShell: `1..6 | % { curl.exe -s localhost:8080/api/health }`

The `served_by` field shows the container that answered. In the web app, the same name appears in the sidebar after each diagnosis.

Other commands: `docker compose logs -f api` (logs), `docker compose down` (stop everything).
Compose runs the web app as a single replica, because Streamlit keeps each user's session in one server. Scale the API, not the web app.

## 4. Step 3: GitHub and automatic image builds

Create an empty public repo, for example `plant-disease-app`, then in this folder:
```bash
git init && git add . && git commit -m "Plant disease platform"
git branch -M main
git remote add origin https://github.com/smetirabi-arch/plant-disease-app.git
git push -u origin main
```
GitHub Actions (`.github/workflows/ci.yml`) runs the tests, then builds and pushes
`ghcr.io/smetirabi-arch/plant-disease-api` and `...-web`, tagged `latest` and with the commit SHA.
Packages are private by default: on GitHub open your profile > **Packages** > each image > **Package settings** > change visibility to **Public**, so a cluster can pull them without credentials.

The same repo still works on **Streamlit Community Cloud** (main file `app.py`, Python 3.12): without `API_URL` the app runs in local mode, as before.

## 5. Step 4: Kubernetes on your laptop

1. **Create a cluster.** Easiest: Docker Desktop > Settings > **Kubernetes** > Enable. Check with `kubectl get nodes`.
   Alternatives: `kind create cluster` or `minikube start`.
2. **Build the images locally:**
   ```bash
   docker build -f Dockerfile.api -t plant-disease-api:local .
   docker build -f Dockerfile.web -t plant-disease-web:local .
   ```
   kind: `kind load docker-image plant-disease-api:local plant-disease-web:local`
   minikube: `minikube image load plant-disease-api:local` and the same for the web image.
3. **Deploy:**
   ```bash
   kubectl apply -k k8s/overlays/local
   kubectl -n plant-disease get pods -w        # api pods need 1 to 2 minutes to become Ready
   ```
4. **Open the app.** Docker Desktop exposes the gateway on **http://localhost:8080**. On kind or minikube use
   `kubectl -n plant-disease port-forward svc/gateway 8080:8080`.

What to show in a demo:
```bash
kubectl -n plant-disease scale deployment api --replicas=4      # scale up by hand
kubectl -n plant-disease get pods -l app=api
kubectl -n plant-disease delete pod <one-api-pod-name>          # self-healing: it is recreated
kubectl -n plant-disease rollout restart deployment api         # rolling update without downtime
kubectl -n plant-disease rollout status deployment api
kubectl -n plant-disease logs deploy/api
```
**Autoscaling (HPA)** needs the metrics server (Docker Desktop does not include it):
```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl -n kube-system patch deployment metrics-server --type=json -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl -n plant-disease get hpa -w          # the API scales between 2 and 6 pods above 70 % CPU
```
(`--kubelet-insecure-tls` is only acceptable on a local test cluster.)

Optional Kindwise key: copy `k8s/secret.example.yaml` to `k8s/secret.yaml`, edit it, run `kubectl apply -f k8s/secret.yaml`, then `kubectl -n plant-disease rollout restart deployment web`.
Clean up: `kubectl delete -k k8s/overlays/local`.

## 6. Step 5: a real cluster (cloud or server)

1. Wait for the GitHub Actions run to finish and make both packages public (step 3).
2. Pin the images to an exact commit instead of `latest`:
   ```bash
   cd k8s/base
   kustomize edit set image ghcr.io/smetirabi-arch/plant-disease-api=ghcr.io/smetirabi-arch/plant-disease-api:<commit-sha>
   kustomize edit set image ghcr.io/smetirabi-arch/plant-disease-web=ghcr.io/smetirabi-arch/plant-disease-web:<commit-sha>
   cd ../..
   ```
3. `kubectl apply -k k8s/base`, then `kubectl -n plant-disease get svc gateway`: the `EXTERNAL-IP` is the public address on port 8080.
4. HTTPS: terminate TLS in front of the gateway (a cloud load balancer or Gateway API). The popular ingress-nginx controller was retired in March 2026, so this project does not use it: the gateway is a plain nginx Deployment that works on any cluster.

## 7. What is verified

Tested in my sandbox: 7 tests pass (prediction equals your notebook's 77.14 %, API, Grad-CAM endpoint, web app calling the API, and a friendly error when the API is down); both nginx configs run against a real API and a real Streamlit server (routing, `/api` prefix, docs, WebSocket upgrade); all 11 Kubernetes objects pass strict schema validation (kubeconform, Kubernetes 1.30 schemas) and `kustomize build` works for both overlays.

Not tested (no Docker or cluster here): `docker build`, `docker compose up` (including nginx re-resolving replicas after `--scale`), the pods starting on a real cluster, the HPA, and the GitHub Actions workflow. Check the action versions in `ci.yml` against the latest ones if a step fails.

## 8. Troubleshooting

| Symptom | Fix |
|---|---|
| `api` stays "starting" for minutes | normal at first: the model loads. Check `docker compose logs api`. Give Docker at least 4 GB RAM |
| Pods `OOMKilled` | raise the memory limit in `k8s/base/api-deployment.yaml` or give Docker more RAM |
| Pods `ImagePullBackOff` | locally: the images were not built or loaded into the cluster (step 4.2). Registry: make the packages public |
| `kubectl get hpa` shows `<unknown>` | the metrics server is missing (step 4) |
| Web app says the diagnosis service is unavailable | the API is not ready yet or crashed: `kubectl -n plant-disease get pods`, `kubectl logs deploy/api` |
| Port 8080 already used | change `"8080:80"` in `docker-compose.yml` |

## 9. In your report

Keep the project objective unchanged. Present Docker Compose and Kubernetes in a short "Deployment and scalability" section, labelled as an extension of step 7 (deployment).
