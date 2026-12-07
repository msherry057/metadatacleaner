"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { FAQ_ITEMS, type FaqItem } from "@/lib/site-pages";
import { ArrowRightIcon } from "@/components/ui/icons";

const CATEGORIES: readonly ("All" | FaqItem["category"])[] = [
  "All",
  "General",
  "Privacy & Storage",
  "Formats & Cleaning",
  "Forensics & C2PA",
];

export function FaqExplorer() {
  const [selectedCategory, setSelectedCategory] =
    useState<(typeof CATEGORIES)[number]>("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [openIds, setOpenIds] = useState<string[]>([FAQ_ITEMS[0].id]);

  const filteredItems = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    return FAQ_ITEMS.filter((item) => {
      if (selectedCategory !== "All" && item.category !== selectedCategory) {
        return false;
      }
      if (!query) {
        return true;
      }
      return (
        item.question.toLowerCase().includes(query) ||
        item.answer.toLowerCase().includes(query) ||
        item.category.toLowerCase().includes(query)
      );
    });
  }, [selectedCategory, searchQuery]);

  const toggleItem = (id: string) => {
    setOpenIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const expandAll = () => {
    setOpenIds(filteredItems.map((item) => item.id));
  };

  const collapseAll = () => {
    setOpenIds([]);
  };

  return (
    <div className="space-y-6">
      {/* Search + Category Filters */}
      <section
        aria-label="Filter FAQ topics"
        className="mrl-panel space-y-4 p-4 sm:p-5"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 flex-1">
            <label htmlFor="faq-search-input" className="sr-only">
              Search frequently asked questions
            </label>
            <input
              id="faq-search-input"
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Search topics (e.g., 10 MB, TIFF, C2PA, cookies, PDF signatures)..."
              className="mrl-input min-h-10 w-full px-3.5 py-2"
            />
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={expandAll}
              disabled={filteredItems.length === 0}
              className="mrl-btn-secondary text-xs"
            >
              Expand all
            </button>
            <button
              type="button"
              onClick={collapseAll}
              disabled={openIds.length === 0}
              className="mrl-btn-secondary text-xs"
            >
              Collapse all
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--mrl-border)] pt-3.5">
          <div
            role="group"
            aria-label="FAQ categories"
            className="flex flex-wrap gap-1.5"
          >
            {CATEGORIES.map((category) => {
              const active = selectedCategory === category;
              return (
                <button
                  key={category}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setSelectedCategory(category)}
                  className={`rounded-sm border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)] ${
                    active
                      ? "border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]"
                      : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)] hover:border-[var(--mrl-accent)] hover:text-[var(--mrl-accent)]"
                  }`}
                >
                  {category}
                </button>
              );
            })}
          </div>

          <span className="font-mono text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
            {filteredItems.length} of {FAQ_ITEMS.length} topic(s)
          </span>
        </div>
      </section>

      {/* Accordion List */}
      {filteredItems.length === 0 ? (
        <section className="mrl-panel-muted space-y-3 p-8 text-center">
          <p className="text-sm font-medium text-[var(--mrl-ink)]">
            No matching questions found
          </p>
          <p className="text-xs text-[var(--mrl-ink-secondary)]">
            Try another search keyword or clear the active category filter.
          </p>
          <button
            type="button"
            onClick={() => {
              setSearchQuery("");
              setSelectedCategory("All");
            }}
            className="mrl-btn-secondary"
          >
            Reset filters
          </button>
        </section>
      ) : (
        <div className="space-y-3">
          {filteredItems.map((item) => {
            const isOpen = openIds.includes(item.id);
            const panelId = `faq-answer-${item.id}`;
            const buttonId = `faq-question-${item.id}`;
            return (
              <article
                key={item.id}
                className={`mrl-panel overflow-hidden transition-colors ${
                  isOpen ? "border-[var(--mrl-accent)]" : ""
                }`}
              >
                <h2 className="m-0">
                  <button
                    id={buttonId}
                    type="button"
                    aria-expanded={isOpen}
                    aria-controls={panelId}
                    onClick={() => toggleItem(item.id)}
                    className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left transition-colors hover:bg-[var(--mrl-bg)] focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[var(--mrl-accent)]"
                  >
                    <div className="min-w-0 space-y-1">
                      <span className="mrl-section-kicker block">
                        {item.category}
                      </span>
                      <span className="block text-sm font-medium text-[var(--mrl-ink)] sm:text-[15px]">
                        {item.question}
                      </span>
                    </div>

                    <span
                      aria-hidden="true"
                      className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-sm border text-sm font-medium transition-transform duration-150 ${
                        isOpen
                          ? "rotate-45 border-[var(--mrl-accent-fill)] bg-[var(--mrl-accent-fill)] text-[var(--mrl-accent-ink)]"
                          : "border-[var(--mrl-border)] bg-[var(--mrl-surface)] text-[var(--mrl-ink-secondary)]"
                      }`}
                    >
                      +
                    </span>
                  </button>
                </h2>

                {isOpen && (
                  <div
                    id={panelId}
                    role="region"
                    aria-labelledby={buttonId}
                    className="mrl-supporting mrl-panel-reveal border-t border-[var(--mrl-border)] bg-[var(--mrl-surface-subtle)] px-5 py-4 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]"
                  >
                    {item.answer}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      <section className="mrl-panel flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <p className="text-sm font-medium text-[var(--mrl-ink)]">
            Need full processing details?
          </p>
          <p className="text-xs text-[var(--mrl-ink-secondary)]">
            Review our Privacy Policy or explore every tool route.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link href="/privacy" className="mrl-btn-secondary">
            Privacy Policy
          </Link>
          <Link href="/tools" className="mrl-btn-primary">
            Tools Overview
            <ArrowRightIcon className="h-3.5 w-3.5" />
          </Link>
        </div>
      </section>
    </div>
  );
}
