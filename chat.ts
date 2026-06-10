import type { VercelRequest, VercelResponse } from "@vercel/node";
import Groq from "groq-sdk";

const groq = new Groq({ apiKey: process.env.GROQ_API_KEY });

export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const { message, history = [] } = req.body ?? {};

  if (!message || typeof message !== "string") {
    return res.status(400).json({ error: "Invalid request" });
  }

  const messages = [
    ...history,
    { role: "user" as const, content: message },
  ];

  try {
    const completion = await groq.chat.completions.create({
      model: "llama-3.3-70b-versatile",
      messages,
    });

    const reply = completion.choices[0].message.content ?? "";
    const updatedHistory = [
      ...messages,
      { role: "assistant" as const, content: reply },
    ];

    return res.json({ reply, history: updatedHistory });
  } catch {
    return res.status(500).json({ error: "AI service unavailable" });
  }
}
