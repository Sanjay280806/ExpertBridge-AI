"use client";

import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { download, errorMessage } from "@/lib/api";

type Props = { sourceId: string; title: string; className?: string };

/** Downloads the whole document. Works only while the reader may still use it. */
export function OpenDocument({ sourceId, title, className }: Props) {
  const [busy, setBusy] = useState(false);
  async function open() {
    setBusy(true);
    try {
      await download(`/knowledge/sources/${sourceId}/file`);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      className={className}
      aria-label={`Open the document ${title}`}
      disabled={busy}
      onClick={open}
    >
      <Download aria-hidden /> Open document
    </Button>
  );
}
