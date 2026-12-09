# SpecPath

SpecPath checks whether a student's computer can handle different technology tracks. It gives deterministic feasibility verdicts, readiness scores, upgrade advice, learning roadmaps, resources, AI explanations, laptop comparison, and saved assessment history.

## Run in VS Code (Windows, macOS, or Linux)

### 1. Install the tools

- Install [Node.js LTS](https://nodejs.org/) (choose the LTS version).
- Install [Visual Studio Code](https://code.visualstudio.com/).

### 2. Open the project

1. Extract the ZIP file.
2. Open VS Code.
3. Click **File → Open Folder** and select the extracted `SpecPath` folder.
4. In VS Code, click **Terminal → New Terminal**.

### 3. Install and run

In the VS Code terminal, run:

```sh
npm install
npm run dev
```

Wait until the terminal shows a local address, normally `http://localhost:8080`. Open that address in your browser.

To stop the app, press `Ctrl + C` in the terminal. To start it again later, open the same folder in VS Code and run `npm run dev` only; you do not need to install everything again.

### 4. Student accounts and saved history

The included `.env` file contains the public connection settings for Lovable Cloud. Email/password sign-up is enabled. A new student must open the confirmation email before signing in. After signing in, each new assessment saves the machine, learner profile, and verdicts so they can be opened on another device.

The app also works without an account, but guest history stays only in that browser.

## Useful commands

```sh
npm run dev       # Start the app
npm run test      # Run the rule-engine and routing tests
npm run build     # Create a production build
```

## Main pages

- `/` — project introduction
- `/assess` — machine assessment, AI mentor, roadmap and report
- `/compare` — compare two laptops
- `/history` — saved assessments and full results
- `/auth` — student sign-up and login
- `/admin` — knowledge-base facts and proposals

## Built with

TanStack Start, React, TypeScript, Tailwind CSS, Lovable Cloud, and Lovable AI Gateway.
