"use client";

import { createContext, type ReactNode, useCallback, useContext, useEffect } from "react";

import type { Language } from "@/types/api";

import { TRANSLATIONS } from "./translations";

/**
 * The language of the interface (slice 7.6). The English text itself is the key, so a text without
 * a translation stays in English and nothing is ever blank. Text from people and documents is
 * never translated here.
 */

export const LANGUAGES: Record<Language, string> = { en: "English", hi: "हिन्दी", ta: "தமிழ்" };

const CurrentLanguage = createContext<Language>("en");

export function LanguageProvider({
  language,
  children,
}: {
  language: Language;
  children: ReactNode;
}) {
  // Tells screen readers and the browser how to read the page.
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);
  return <CurrentLanguage value={language}>{children}</CurrentLanguage>;
}

type Translate = (text: string, values?: Record<string, string | number>) => string;

/** `t("Hello {name}", { name })`. English when there is no provider around it. */
export function useT(): Translate {
  const language = useContext(CurrentLanguage);
  return useCallback(
    (text, values) => {
      const found = language === "en" ? text : (TRANSLATIONS[language][text] ?? text);
      if (!values) return found;
      return found.replace(/\{(\w+)\}/g, (whole, name) => String(values[name] ?? whole));
    },
    [language],
  );
}

/** For components that also run on the server: `<T>My tickets</T>`. */
export function T({ children }: { children: string }) {
  return useT()(children);
}
