"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  CalendarX,
  CircleCheck,
  CircleX,
  Hourglass,
  LoaderCircle,
  type LucideIcon,
  ShieldQuestion,
  ThumbsDown,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api";
import type { Category, KnowledgeSource } from "@/types/api";

export const SOURCES = ["knowledge-sources"];
export const SOURCE = ["knowledge-source"];
// The largest value that the API allows for MAX_UPLOAD_SIZE_MB.
export const MAX_FILE_MB = 20;
export const FILE_TYPES = /\.(pdf|docx|txt|md)$/i;
export const FILE_TYPE_ERROR = "Choose a PDF, Word (.docx), text (.txt) or Markdown (.md) file";
export const ACCEPT = ".pdf,.docx,.txt,.md";

/** Every list and detail of documents, and the home page, which counts them. */
export function useRefreshSources() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: SOURCES }),
      queryClient.invalidateQueries({ queryKey: SOURCE }),
      queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
    ]);
}

export function useCategories() {
  return useQuery({
    queryKey: ["knowledge-categories"],
    queryFn: () => api<Category[]>("/knowledge/categories"),
    staleTime: 5 * 60_000,
  });
}

type State = { label: string; icon: LucideIcon; className: string; spin?: boolean };

export function describe(source: KnowledgeSource): State {
  const { status, approval_status } = source;
  if (status === "archived") {
    return { label: "Archived", icon: Archive, className: "bg-secondary" };
  }
  if (status === "failed") {
    return { label: "Failed", icon: CircleX, className: "bg-destructive/10 text-destructive" };
  }
  if (status === "pending") {
    return { label: "Waiting to be processed", icon: Hourglass, className: "bg-secondary" };
  }
  if (status === "processing") {
    return {
      label: "Processing",
      icon: LoaderCircle,
      className: "bg-ai-soft text-ai",
      spin: true,
    };
  }
  if (approval_status === "rejected") {
    return { label: "Rejected", icon: ThumbsDown, className: "bg-destructive/10 text-destructive" };
  }
  if (source.is_expired) {
    return { label: "Expired", icon: CalendarX, className: "bg-warning-soft text-warning" };
  }
  if (approval_status === "approved") {
    return {
      label: "Used by the AI",
      icon: CircleCheck,
      className: "bg-success-soft text-success",
    };
  }
  return {
    label: "Indexed, needs approval",
    icon: ShieldQuestion,
    className: "bg-warning-soft text-warning",
  };
}

export function SourceBadge({ source }: { source: KnowledgeSource }) {
  const { label, icon: Icon, className, spin } = describe(source);
  return (
    <Badge className={className} variant="secondary">
      <Icon aria-hidden className={spin ? "animate-spin" : undefined} /> {label}
    </Badge>
  );
}

export function isBusy(source: KnowledgeSource) {
  return source.status === "pending" || source.status === "processing";
}

export function canApprove(source: KnowledgeSource) {
  return source.status === "indexed" && source.approval_status !== "approved" && !source.is_expired;
}
