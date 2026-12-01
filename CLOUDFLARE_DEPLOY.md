# Deploy the PVM web app to Cloudflare

The Python web server and Stockfish run in a Linux Docker container. A Cloudflare Worker forwards browser requests to that container.

## Requirements

- Cloudflare Workers Paid plan (required for Containers)
- Docker running locally
- Node.js and npm
- Cloudflare account with Wrangler access

## Run locally

Run the app directly in Docker:

```powershell
docker build -t pvm-web .
docker run --rm -p 8080:8080 pvm-web
```

Open `http://localhost:8080`.

To run through the Cloudflare Worker locally:

```powershell
npm install
npm run dev
```

Docker must be running for both workflows.

## Deploy

```powershell
npm install
npx wrangler login
npm run deploy
```

Wrangler builds and uploads the Docker image and deploys the Worker. It prints the Worker URL after deployment.

Analysis files are kept in the container's temporary filesystem and are available through the job's download links while that container instance is running. Protect a public deployment with Cloudflare Access before sharing it.
