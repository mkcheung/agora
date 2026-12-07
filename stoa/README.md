# Stoa

The React frontend for Agora. This is a minimal JavaScript scaffold for learning by writing the application yourself.

## Run locally

From Agora's root directory:

```sh
cd stoa
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. The page currently shows only the Stoa heading and its description. FastAPI does not need to be running to view this page.

Node 22.18.0 and npm 10.9.3 were used for setup. The generated lockfile records the installed dependency versions. Use `npm ci` to restore those versions in an existing checkout.

## What is prepared

- React and React DOM, using JavaScript and JSX.
- Vite development server and production build.
- Oxlint, supplied by the current Vite template, for JavaScript/JSX linting.
- Redux Toolkit, React Redux, and Redux Saga packages, installed for later lessons.
- A local development proxy: browser requests to `/api/...` are forwarded to `http://127.0.0.1:8000/api/...` while Vite is running. The `/api` prefix is preserved.

The placeholder page makes no HTTP requests. There is no Redux store, Provider, saga, form state, or submission behavior yet.

## Files to learn first

| Path | Purpose |
| --- | --- |
| `index.html` | Contains the root DOM element and loads the JavaScript entry point. |
| `src/main.jsx` | Mounts React and renders App inside StrictMode. |
| `src/App.jsx` | The starting page, where you will compose your components. |
| `src/index.css` | Global styles. |
| `src/App.css` | Styles for the App layout. |
| `vite.config.js` | React tooling, development host/port, and API proxy. |
| `package.json` | Dependencies and npm commands. |

The empty directories below have `.gitkeep` placeholders only. Create implementation files as you reach their lessons:

```text
src/
  api/                 HTTP helpers and fake API adapter
  app/                 Redux store and root saga
  components/          RequestForm, RequestStatus, and ResultView
  features/request/    Request slice, selectors, and sagas
```

## Your first exercise

1. Create `src/components/RequestForm.jsx` with a label, textarea, and submit button.
2. Import and render it from App. Begin with static markup.
3. Add RequestStatus and ResultView using fixed example text passed through props.
4. Then follow the learning plan for controlled inputs, Redux, and Redux Saga.

Follow the repository's `FRONTEND_LEARNING_PLAN.md` (also `output/pdf/FRONTEND_LEARNING_PLAN.pdf`). Lessons 1–5 use a fake API in the browser; Lessons 6–7 connect to the existing synchronous `POST /api/inquiry`; the background job endpoints for whole-book translations come in Part 3.

Use fake data while learning the UI. Connect submission through Redux Saga when you reach that lesson. The backend's credentials stay in Agora's Python environment.

## Checks

```sh
npm run lint
npm run build
```

`npm run preview` serves the production build for local inspection after building. The development proxy is tooling configuration, not a deployed backend.
