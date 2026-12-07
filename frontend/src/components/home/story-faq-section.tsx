"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";

const HOME_FAQS = [
  {
    id: "what-is-removed",
    question: "What hidden metadata does Metadata Cleaner remove?",
    answer:
      "It removes camera make and model, GPS location coordinates, capture timestamps, editing software history, author names, comments, custom document properties, and XML metadata streams from supported photos and documents.",
  },
  {
    id: "how-privacy-works",
    question: "How does removing metadata protect my privacy?",
    answer:
      "Photos and documents often carry exact GPS coordinates, device serial details, author names, and edit history without you realizing it. Removing those fields before sharing keeps your location, identity, and tools private.",
  },
  {
    id: "supported-formats",
    question: "Which file formats and sizes are supported?",
    answer:
      "Full inspection, cleaning, comparison, and reporting work on JPEG, PNG, WebP images as well as PDF and Word (.docx) documents up to 10 MB per file. TIFF and HEIC files support quick read-only file checks.",
  },
  {
    id: "verify-cleanup",
    question: "How can I verify that the metadata was actually removed?",
    answer:
      "Every clean action automatically checks the new file and shows a before-and-after count. You can also open the Compare tool to inspect SHA-256 hashes and tag differences side by side, or export a PDF, CSV, or JSON report.",
  },
  {
    id: "file-retention",
    question: "Are my uploaded files saved permanently?",
    answer:
      "No. Files are processed temporarily to generate your results or cleaned copy and are never stored in permanent archives. Cleaned downloads expire after 10 minutes in temporary memory.",
  },
] as const;

export function StoryFaqSection() {
  const [openId, setOpenId] = useState<string | null>(HOME_FAQS[0].id);

  return (
    <section
      id="story-faq"
      aria-labelledby="story-faq-heading"
      className="relative bg-[var(--mrl-bg)] py-14 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="mb-12 border-t border-[var(--mrl-border)]/70 sm:mb-16" />

        <div className="grid gap-10 lg:grid-cols-12 lg:gap-14">
          <div className="space-y-4 lg:col-span-4" data-story-reveal data-story-lr="left">
            <p className="mrl-section-kicker tracking-[0.12em]">
              05 · FAQs
            </p>
            <h2
              id="story-faq-heading"
              className="mrl-display text-3xl leading-[1.06] tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-[2.5rem] lg:text-[2.85rem]"
            >
              Frequently asked questions
            </h2>
            <p className="mrl-supporting text-base leading-[1.68] text-[var(--mrl-ink-secondary)]">
              Everything you need to know before cleaning photos or documents.
            </p>
          </div>

          <div className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)] lg:col-span-8">
            {HOME_FAQS.map((item) => {
              const isOpen = openId === item.id;
              return (
                <div key={item.id} className="py-1">
                  <button
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={`home-faq-panel-${item.id}`}
                    onClick={() => setOpenId(isOpen ? null : item.id)}
                    className="flex w-full items-center justify-between gap-4 py-4 text-left transition-colors hover:text-[var(--mrl-accent)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
                  >
                    <span className="text-base font-semibold tracking-tight text-[var(--mrl-ink)] sm:text-[1.0625rem]">
                      {item.question}
                    </span>
                    <ChevronDown
                      strokeWidth={1.65}
                      aria-hidden="true"
                      className={`h-4 w-4 shrink-0 text-[var(--mrl-ink-secondary)] transition-transform duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] ${
                        isOpen ? "rotate-180 text-[var(--mrl-accent)]" : ""
                      }`}
                    />
                  </button>

                  <div
                    id={`home-faq-panel-${item.id}`}
                    data-open={isOpen ? "true" : "false"}
                    className="mrl-faq-panel"
                  >
                    <div>
                      <p className="pb-5 pr-8 text-sm leading-relaxed text-[var(--mrl-ink-secondary)] sm:text-base">
                        {item.answer}
                      </p>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
