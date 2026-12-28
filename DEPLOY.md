# Deployment guide: open the app live and scale it

Goal: (1) a public link people can open, (2) the ability to scale the API.
You only need one file: **`plant_disease_platform.zip`** (this folder). Everything below uses it.

## Which route gives what

| Route | Public link | You can scale it | Cost | Stays online |
|---|---|---|---|---|
| **A. Streamlit Community Cloud** | yes, permanent `*.streamlit.app` | no, the platform decides | free | sleeps after 12 h without visitors |
| **B. Docker Compose on your PC** | no, only `localhost:8080` | **yes** (`--scale api=N`) | free | while your PC is on |
| **B+. B with a Cloudflare quick tunnel** | yes, temporary `https://....trycloudflare.com` | **yes** | free | while your PC and the tunnel run |
| **C. Docker Compose on a VPS** | yes, permanent (IP, or domain with HTTPS) | **yes** | paid server | 24/7 |
| **D. Kubernetes (local)** | with a tunnel | **yes**, plus autoscaling | free | while your PC is on |

**Recommended for your presentation: A + B+.** A gives a permanent link to put on your slide and CV. B+ lets you open the app live and scale it in front of the jury. Choose C if the app must stay online all the time.

Honest note: Streamlit Cloud runs one copy of your app and you cannot add replicas there. Scaling needs Docker Compose or Kubernetes on a machine that stays on.

---

## Route A: permanent public link (about 15 minutes)

1. Unzip `plant_disease_platform.zip`.
2. Create an empty **public** repo on GitHub named `plant-disease-platform`, then in the folder:
   ```bash
   git init
   git add .
   git commit -m "Plant disease platform"
   git branch -M main
   git remote add origin https://github.com/smetirabi-arch/plant-disease-platform.git
   git push -u origin main
   ```
3. On share.streamlit.io: **Create app**, repo `smetirabi-arch/plant-disease-platform`, branch `main`, main file `app.py`, **Advanced settings: Python 3.12**, then **Deploy**. The first build takes several minutes (TensorFlow).
4. Check: open the link and upload `samples/sample_leaf.png`. You should see **Corn, Common rust, about 77 %**.

If you already deployed `plant-disease-app` successfully, route A is done: you can keep that link.

## Route B: run and scale on your PC with Docker Compose

1. Install **Docker Desktop** (Windows: enable WSL 2). In Settings > Resources give it **6 to 8 GB RAM**.
2. Open a terminal in the unzipped folder:
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
   Wait until `api` shows **healthy**. The model takes 1 to 2 minutes to load.
3. Open **http://localhost:8080** (app) and **http://localhost:8080/api/docs** (API).
4. **Scale the API:**
   ```bash
   docker compose up -d --scale api=3
   docker compose ps
   docker stats
   ```
5. **Prove the load balancing:** run this 6 times and watch `served_by` change.
   - PowerShell: `1..6 | % { curl.exe -s localhost:8080/api/health }`
   - Linux/macOS: `for i in 1 2 3 4 5 6; do curl -s localhost:8080/api/health; echo; done`
   In the web app, the name of the answering container also appears in the sidebar after each diagnosis.
6. Scale back: `docker compose up -d --scale api=1`. Stop everything: `docker compose down`.

Each API replica uses about 1 GB of RAM, so 3 replicas need about 3 GB plus the rest.

## Route B+: make route B public with a free tunnel

1. Install cloudflared. Windows: `winget install --id Cloudflare.cloudflared`.
2. With route B running, in a second terminal:
   ```bash
   cloudflared tunnel --url http://localhost:8080
   ```
3. It prints a `https://something.trycloudflare.com` address. Open it, or send it to anyone.

What to know (from Cloudflare's documentation): no account or domain is needed, the address changes every time and stops working when you close the command, it is meant for testing, there is no uptime guarantee, and it handles at most 200 requests in flight at a time. To limit who can open it, add `--allowed-mail you@example.com` and visitors must confirm their email first. Streamlit uses WebSockets and the quick tunnel documentation only lists Server-Sent Events as unsupported, but I have not run this combination myself, so test it before your presentation.

## Route C: always online on a VPS

You need a rented Ubuntu 22.04 or 24.04 server with **at least 4 GB RAM** (2 vCPU, 20 GB disk) and its public IP address. Open ports **22** (SSH) and **80** in its firewall.

```bash
ssh root@YOUR-SERVER-IP
curl -fsSL https://get.docker.com | sh
git clone https://github.com/smetirabi-arch/plant-disease-platform.git
cd plant-disease-platform
PUBLIC_PORT=80 docker compose up -d --build --scale api=2
docker compose ps
```
Open **http://YOUR-SERVER-IP/**. Scale with `PUBLIC_PORT=80 docker compose up -d --scale api=4` (watch `docker stats`). Update after a `git push`: `git pull && PUBLIC_PORT=80 docker compose up -d --build`.

**HTTPS with a domain (optional):** point a DNS `A` record of your domain to the server IP, open ports 80 and 443, then:
```bash
DOMAIN=plant.example.com docker compose --profile https up -d --build --scale api=2
```
Caddy gets and renews the certificate automatically. Then close port 8080 in the firewall.

Before making it public: the app accepts photo uploads (10 MB maximum) and has no login. That is fine for a demo, but do not put secrets in it, and add the `KINDWISE_API_KEY` only if you accept that visitors can use your quota.

## Route D: Kubernetes (optional extra)

Follow **README.md, section 5** (local cluster, `kubectl apply -k k8s/overlays/local`). To open it publicly, run `kubectl -n plant-disease port-forward svc/gateway 8080:8080` and then the same `cloudflared` command as in B+. Scale with `kubectl -n plant-disease scale deployment api --replicas=4`.

---

## Checklist: how you know it works

- [ ] The link opens and shows the app.
- [ ] `samples/sample_leaf.png` gives Corn, Common rust, about 77 %.
- [ ] `/api/docs` opens (routes B, B+, C).
- [ ] After `--scale api=3`, `/api/health` shows different `served_by` names.
- [ ] Stopping one API container does not take the app down, as the other replicas keep answering.

## If something goes wrong

| Problem | Fix |
|---|---|
| `api` stays "starting" | wait 2 minutes, then `docker compose logs api`. Give Docker at least 4 GB RAM |
| Build fails with "no space left" | free disk space: `docker system prune` |
| Port 8080 or 80 already used | set another port: `PUBLIC_PORT=8081 docker compose up -d` |
| The tunnel link shows an error | check that `http://localhost:8080` works first, then restart cloudflared |
| Streamlit Cloud says "Oh no" | **Manage app**, read the logs, reboot. If it is out of memory, use route B or C |

## What was and was not tested

Tested before delivery: 7 automated tests, both nginx configs against a real API and Streamlit server, and strict Kubernetes manifest validation. **Not tested here** (no Docker in my sandbox): `docker compose up`, the VPS commands, the HTTPS add-on and the tunnel. If a command fails, send me the exact error text.
