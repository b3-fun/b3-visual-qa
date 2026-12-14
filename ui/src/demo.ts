import { Globe, ScanSearch, ClipboardCheck } from "lucide-react"

export const guide = {
  repo: "b3-visual-qa",
  title: "Visual QA",
  summary: "See what might break before you ship a page.",
  action: "Open Visual QA",
  steps: [
    { icon: Globe, title: "Choose a page", text: "Enter a public URL you can test. Live audits use credits." },
    { icon: ScanSearch, title: "Review the capture", text: "Check the most serious finding first. Look at the screenshot and the rule it triggered." },
    { icon: ClipboardCheck, title: "Hand off a fix", text: "Copy the ticket, then recheck the page after the next release." },
  ],
}
