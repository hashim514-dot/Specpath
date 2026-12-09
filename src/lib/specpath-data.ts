// SpecPath knowledge base (sample published facts). Easy to edit: add a track by copying one object.

export type Machine = {
  ramGB: number;
  storageGB: number;
  cpuCores: number;
  hasGPU: boolean;
  vramGB: number;
  os: "Windows" | "Linux" | "macOS";
};

export type Profile = {
  interests: string[];
  skillLevel: "Beginner" | "Intermediate" | "Advanced";
  budget: "Free only" | "Low" | "Any";
  hoursPerWeek: number;
};

// A "fact" = the hardware requirement of a track, with a version number.
export type TrackFact = {
  trackId: string;
  version: number;
  minRamGB: number;
  minStorageGB: number;
  minCores: number;
  needsGPU: boolean;
  minVramGB: number;
  allowedOS: string[];
};

export type Resource = {
  id: string;
  title: string;
  url: string;
  type: "Free" | "Paid";
  defaultRating: number; // 1-5
};

export type Track = {
  id: string;
  name: string;
  interest: string;
  workaround: string; // shown when the machine is weak
  alternatives: string[];
  roadmap: { step: string; resources: Resource[] }[];
};

export const INTERESTS = ["Web", "Mobile", "AI/ML", "Data", "Games", "Cyber Security"];

export const TRACKS: Track[] = [
  {
    id: "web",
    name: "Web Development",
    interest: "Web",
    workaround: "Use an online editor like StackBlitz or GitHub Codespaces.",
    alternatives: ["Use a cloud IDE in the browser"],
    roadmap: [
      {
        step: "Learn HTML & CSS",
        resources: [
          {
            id: "r1",
            title: "freeCodeCamp Responsive Web Design",
            url: "https://www.freecodecamp.org",
            type: "Free",
            defaultRating: 4.7,
          },
          {
            id: "r2",
            title: "MDN Web Docs",
            url: "https://developer.mozilla.org",
            type: "Free",
            defaultRating: 4.8,
          },
        ],
      },
      {
        step: "Learn JavaScript",
        resources: [
          {
            id: "r3",
            title: "javascript.info",
            url: "https://javascript.info",
            type: "Free",
            defaultRating: 4.8,
          },
          {
            id: "r4",
            title: "Udemy: The Complete JavaScript Course",
            url: "https://www.udemy.com",
            type: "Paid",
            defaultRating: 4.6,
          },
        ],
      },
      {
        step: "Learn React",
        resources: [
          {
            id: "r5",
            title: "react.dev Learn",
            url: "https://react.dev/learn",
            type: "Free",
            defaultRating: 4.7,
          },
        ],
      },
      {
        step: "Build & deploy 3 projects",
        resources: [
          {
            id: "r6",
            title: "The Odin Project",
            url: "https://www.theodinproject.com",
            type: "Free",
            defaultRating: 4.6,
          },
        ],
      },
    ],
  },
  {
    id: "mobile",
    name: "Android App Development",
    interest: "Mobile",
    workaround: "Test apps on your real phone with USB debugging instead of the emulator.",
    alternatives: ["Flutter with a physical device", "Cloud emulators like Appetize"],
    roadmap: [
      {
        step: "Learn Kotlin basics",
        resources: [
          {
            id: "r7",
            title: "Kotlin Docs",
            url: "https://kotlinlang.org/docs",
            type: "Free",
            defaultRating: 4.5,
          },
        ],
      },
      {
        step: "Android Studio & Jetpack Compose",
        resources: [
          {
            id: "r8",
            title: "Android Basics with Compose",
            url: "https://developer.android.com/courses",
            type: "Free",
            defaultRating: 4.7,
          },
          {
            id: "r9",
            title: "Coursera: Android App Development",
            url: "https://www.coursera.org",
            type: "Paid",
            defaultRating: 4.3,
          },
        ],
      },
      {
        step: "Publish an app",
        resources: [
          {
            id: "r10",
            title: "Play Console Guide",
            url: "https://support.google.com/googleplay/android-developer",
            type: "Free",
            defaultRating: 4.2,
          },
        ],
      },
    ],
  },
  {
    id: "ml",
    name: "Machine Learning / Deep Learning",
    interest: "AI/ML",
    workaround: "Train models on free cloud GPUs using Google Colab or Kaggle Notebooks.",
    alternatives: ["Google Colab", "Kaggle Notebooks"],
    roadmap: [
      {
        step: "Python & NumPy",
        resources: [
          {
            id: "r11",
            title: "Kaggle Learn Python",
            url: "https://www.kaggle.com/learn",
            type: "Free",
            defaultRating: 4.6,
          },
        ],
      },
      {
        step: "Machine Learning basics",
        resources: [
          {
            id: "r12",
            title: "Andrew Ng ML Specialization",
            url: "https://www.coursera.org",
            type: "Paid",
            defaultRating: 4.9,
          },
          {
            id: "r13",
            title: "Google ML Crash Course",
            url: "https://developers.google.com/machine-learning/crash-course",
            type: "Free",
            defaultRating: 4.5,
          },
        ],
      },
      {
        step: "Deep Learning with PyTorch",
        resources: [
          {
            id: "r14",
            title: "fast.ai Practical Deep Learning",
            url: "https://course.fast.ai",
            type: "Free",
            defaultRating: 4.8,
          },
        ],
      },
    ],
  },
  {
    id: "data",
    name: "Data Analysis",
    interest: "Data",
    workaround: "Use Google Sheets and Colab for bigger datasets.",
    alternatives: ["Google Colab", "Google Sheets"],
    roadmap: [
      {
        step: "Excel / Sheets",
        resources: [
          {
            id: "r15",
            title: "Google Data Analytics Certificate",
            url: "https://www.coursera.org",
            type: "Paid",
            defaultRating: 4.7,
          },
        ],
      },
      {
        step: "SQL",
        resources: [
          {
            id: "r16",
            title: "SQLBolt",
            url: "https://sqlbolt.com",
            type: "Free",
            defaultRating: 4.6,
          },
        ],
      },
      {
        step: "Python Pandas",
        resources: [
          {
            id: "r17",
            title: "Kaggle Pandas",
            url: "https://www.kaggle.com/learn/pandas",
            type: "Free",
            defaultRating: 4.6,
          },
        ],
      },
    ],
  },
  {
    id: "games",
    name: "Game Development (Unity)",
    interest: "Games",
    workaround: "Start with 2D games or lightweight engines like Godot.",
    alternatives: ["Godot (2D)", "Browser games with Phaser"],
    roadmap: [
      {
        step: "C# basics",
        resources: [
          {
            id: "r18",
            title: "Microsoft Learn C#",
            url: "https://learn.microsoft.com/dotnet/csharp",
            type: "Free",
            defaultRating: 4.5,
          },
        ],
      },
      {
        step: "Unity Essentials",
        resources: [
          {
            id: "r19",
            title: "Unity Learn",
            url: "https://learn.unity.com",
            type: "Free",
            defaultRating: 4.7,
          },
          {
            id: "r20",
            title: "GameDev.tv Unity Course",
            url: "https://www.gamedev.tv",
            type: "Paid",
            defaultRating: 4.6,
          },
        ],
      },
    ],
  },
  {
    id: "cyber",
    name: "Cyber Security",
    interest: "Cyber Security",
    workaround: "Use online labs like TryHackMe instead of running local virtual machines.",
    alternatives: ["TryHackMe", "HackTheBox browser labs"],
    roadmap: [
      {
        step: "Networking basics",
        resources: [
          {
            id: "r21",
            title: "Cisco Networking Basics",
            url: "https://www.netacad.com",
            type: "Free",
            defaultRating: 4.5,
          },
        ],
      },
      {
        step: "Linux & hacking labs",
        resources: [
          {
            id: "r22",
            title: "TryHackMe",
            url: "https://tryhackme.com",
            type: "Free",
            defaultRating: 4.8,
          },
          {
            id: "r23",
            title: "CompTIA Security+",
            url: "https://www.comptia.org",
            type: "Paid",
            defaultRating: 4.4,
          },
        ],
      },
    ],
  },
];

// Initial published facts (version 1).
export const INITIAL_FACTS: TrackFact[] = [
  {
    trackId: "web",
    version: 1,
    minRamGB: 4,
    minStorageGB: 20,
    minCores: 2,
    needsGPU: false,
    minVramGB: 0,
    allowedOS: ["Windows", "Linux", "macOS"],
  },
  {
    trackId: "mobile",
    version: 1,
    minRamGB: 8,
    minStorageGB: 50,
    minCores: 4,
    needsGPU: false,
    minVramGB: 0,
    allowedOS: ["Windows", "Linux", "macOS"],
  },
  {
    trackId: "ml",
    version: 1,
    minRamGB: 16,
    minStorageGB: 50,
    minCores: 4,
    needsGPU: true,
    minVramGB: 6,
    allowedOS: ["Windows", "Linux", "macOS"],
  },
  {
    trackId: "data",
    version: 1,
    minRamGB: 8,
    minStorageGB: 20,
    minCores: 2,
    needsGPU: false,
    minVramGB: 0,
    allowedOS: ["Windows", "Linux", "macOS"],
  },
  {
    trackId: "games",
    version: 1,
    minRamGB: 8,
    minStorageGB: 40,
    minCores: 4,
    needsGPU: true,
    minVramGB: 2,
    allowedOS: ["Windows", "macOS"],
  },
  {
    trackId: "cyber",
    version: 1,
    minRamGB: 8,
    minStorageGB: 60,
    minCores: 4,
    needsGPU: false,
    minVramGB: 0,
    allowedOS: ["Windows", "Linux", "macOS"],
  },
];
