// AI explanation (FR-06). The AI only explains the stored verdict; it never decides it.
import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

const schema = z.object({
  trackName: z.string(),
  verdict: z.string(),
  reasons: z.array(z.string()),
  workaround: z.string().optional(),
  skillLevel: z.string(),
  hoursPerWeek: z.number(),
});

export const aiExplain = createServerFn({ method: "POST" })
  .validator((d) => schema.parse(d))
  .handler(async ({ data }) => {
    const { streamResponse } = await import("@lovable.dev/ai-gateway");
    const prompt = `You are a friendly career mentor. Explain this result to a ${data.skillLevel} student in 3-4 short sentences.
Track: ${data.trackName}
Verdict (do not change it): ${data.verdict}
Reasons: ${data.reasons.join(" ")}
Workaround: ${data.workaround ?? "none"}
Student has ${data.hoursPerWeek} hours per week.
Rules: start the answer with the exact verdict text. Do not invent hardware numbers.`;
    try {
      const stream = await streamResponse({ model: "openai/gpt-6-astra", input: prompt });
      let text = "";
      for await (const ev of stream) if (ev.type === "response.output_text.delta") text += ev.delta;
      return { text, ok: true };
    } catch (e) {
      console.error("AI explain failed", e);
      return { text: "", ok: false };
    }
  });
