export default function handler(_req, res) {
  res.setHeader("Cache-Control", "no-store");
  res.status(404).json({ error: "not_found" });
}
