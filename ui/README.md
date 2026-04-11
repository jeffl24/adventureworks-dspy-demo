# AdventureWorks SQL Chat — UI

React + TypeScript + Vite front-end for the AdventureWorks DSPy demo. The UI
speaks to the FastAPI backend over the same streaming-SSE contract as the
upstream `vivid_cloud_agentic_colab` chat client, but all Cognito / AWS
Amplify code paths have been removed — the app runs fully local and sends
requests without an `Authorization` header (the backend's `JWT_AUTH_MODE=local`
bypass accepts them).

## Scripts

```bash
npm install           # install deps
npm run dev           # vite dev server on :5173 (API at :8000)
npm run build         # production build
npm run preview       # serve the built app locally
npm test              # vitest
npm run lint          # eslint
```

In the Docker Compose stack (`local/docker-compose.yml`) the UI container runs
`npm run build:docker` and serves the static output; `API_HOST` and
`CLIENT_HOST` are baked in as build args so `public/appConfig.js` resolves to
the right origins.

## Auth

`src/lib/auth.ts` is a local-only stub: `getAuthSession()` returns a mock
token, `configureAuth()` and `redirectToLoginPage()` are no-ops. Requests go
out with an empty header set and the API's local JWT mode injects a mock
`local_user` claim.
