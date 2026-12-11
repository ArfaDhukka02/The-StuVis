# The Stu-Vis — Cloud-Deployed 3-Tier Student Analytics Platform

A student analytics dashboard: NGINX serves the page and proxies `/api/*` to a
Flask API, which reads from MySQL. Locally everything runs in Docker Compose. On
AWS, Terraform builds the network, an EC2 app host and a private RDS database,
and the host's boot script deploys the app automatically.

## Architecture

```
Browser ──:8080──▶ NGINX (static files + reverse proxy)
                     │  /api/*
                     ▼
                   Flask API on gunicorn (:5000)
                     │  pooled connections
                     ▼
                   MySQL 8.0  (local: container · AWS: RDS in private subnets)
```

**On AWS (Terraform):**

- VPC `10.0.0.0/16` with one public subnet (`10.0.1.0/24`) for EC2 and two private
  subnets (`10.0.2.0/24`, `10.0.3.0/24`) for the RDS subnet group. RDS requires a
  subnet group spanning two Availability Zones; the database itself is single-AZ.
- EC2 security group: port 8080 for the dashboard. SSH (22) is closed by default
  and opens only to one IP you choose; otherwise connect with SSM Session Manager.
- RDS security group: 3306 only from the EC2 security group. Not publicly accessible.
- RDS generates its master password and keeps it in AWS Secrets Manager. The EC2
  instance role may read only that secret. No password is in code, variables or state.
- The EC2 boot script installs Docker, reads the secret, seeds RDS once, clones
  this repo and starts `docker-compose.prod.yml`.

## Features

- 6 visualizations with Chart.js: average GPA by major, students per major,
  GPA distribution, top-10 leaderboard, enrolment by major, live search and filter
- 541 seeded student records across 7 majors
- REST API with liveness (`/health`) and readiness (`/ready`) endpoints

## API endpoints

| Endpoint | Description |
|---|---|
| `GET /health` | Liveness: the process is up (no DB call) |
| `GET /ready` | Readiness: the API can reach MySQL |
| `GET /students` | All students (supports `?major=`) |
| `GET /students/top` | Top N by GPA (`?limit=`, clamped to 1–100) |
| `GET /analytics/gpa-by-major` | Average GPA per major |
| `GET /analytics/gpa-distribution` | GPA bucket counts |
| `GET /analytics/summary` | Totals and min/avg/max GPA |
| `GET /analytics/students-per-major` | Enrolment per major |

Through NGINX these are served under `/api/...` (for example `/api/summary`).

## Run locally

```bash
cp .env.example .env        # then edit the passwords
docker compose up --build
python3 scripts/smoke_test.py   # checks the page and every API route
```

Open http://localhost:8080

## Deploy to AWS

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # optional: set allowed_ssh_cidr
terraform init
terraform plan
terraform apply
# wait 5–10 minutes for the boot script, then:
python3 ../scripts/smoke_test.py "$(terraform output -raw app_url)"
```

Debug the boot script on the instance (`terraform output ssm_connect_command`):
`sudo tail -f /var/log/cloud-init-output.log`

Remove everything with `terraform destroy`.

## CI (GitHub Actions)

Every push and pull request to `main` runs:

1. `terraform fmt -check` and `terraform validate`
2. API unit tests (`pytest`, database mocked)
3. A full `docker compose` build, then `scripts/smoke_test.py` against the running stack

## Tech stack

- **Cloud:** AWS EC2, RDS (MySQL 8.0), Secrets Manager, IAM, SSM
- **Infrastructure as code:** Terraform
- **Containers:** Docker, Docker Compose
- **Backend:** Python, Flask, gunicorn, mysql-connector-python (connection pool)
- **Frontend:** HTML, CSS, JavaScript, Chart.js
- **Proxy:** NGINX
- **CI:** GitHub Actions
