# SpecPath

SpecPath is a hardware-aware decision support system that helps students identify suitable technology tracks based on their computer specifications, skills, interests, budget, and available resources.

It provides deterministic feasibility verdicts, readiness scores, upgrade advice, learning roadmaps, recommended resources, AI explanations, laptop comparisons, and saved assessment history.

## Run the Project

### 1. Requirements
- Node.js (LTS)
- Visual Studio Code

### 2. Install Dependencies

Open the `SpecPath` folder in VS Code and run:

```bash
npm install
```

### 3. Start the Development Server

```bash
npm run dev
```

Open the local URL shown in the terminal, normally `http://localhost:8080`.

To stop the server, press `Ctrl + C`.

## Useful Commands

```bash
npm run dev
npm run test
npm run build
npm run lint
```

## Main Pages

- `/` — Home
- `/assess` — Machine assessment and AI Mentor
- `/compare` — Laptop comparison
- `/history` — Assessment history
- `/auth` — Student authentication
- `/admin` — Knowledge-base management

## Technology Stack

- TanStack Start
- React
- TypeScript
- Tailwind CSS
- Supabase / Lovable Cloud
- Lovable AI Gateway

## Important Architecture

The deterministic rule engine is responsible for feasibility verdicts. AI is used only for explanations and learning guidance; it does not override the rule engine's verdicts.