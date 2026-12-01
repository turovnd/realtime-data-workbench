import { Copy } from "lucide-react";
import { useState } from "react";

import { formatProvider, type Output } from "@/api";
import { Button } from "@/components/ui";

type Props = { output: Output; sequence: number };

export const CopyTakeaway = ({ output, sequence }: Props) => {
  const [notice, setNotice] = useState("");

  const copy = async () => {
    const quotes = output.evidence.map(quote => `“${quote}”`);
    const note = [
      `Feedback #${sequence} · ${formatProvider(output.provider)}`,
      output.summary,
      ...quotes,
    ].join("\n\n");

    try {
      await navigator.clipboard.writeText(note);
      setNotice("Copied with supporting quotes.");
    } catch {
      setNotice(
        "Clipboard unavailable. Select the takeaway and quotes to copy them."
      );
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="outline" size="sm" onClick={copy}>
        <Copy data-icon="inline-start" /> Copy takeaway
      </Button>
      <span role="status" className="text-sm text-muted-foreground">
        {notice}
      </span>
    </div>
  );
};
