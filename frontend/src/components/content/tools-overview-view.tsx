import Link from "next/link";
import { TOOLS_DETAIL_LIST } from "@/lib/site-pages";
import { ArrowRightIcon, CheckIcon } from "@/components/ui/icons";

export function ToolsOverviewView() {
  return (
    <div className="space-y-10">
      <div className="grid gap-x-10 gap-y-8 md:grid-cols-2">
        {TOOLS_DETAIL_LIST.map((tool) => (
          <article
            key={tool.id}
            className="flex flex-col justify-between border-t border-[var(--mrl-border-strong)] pt-5"
          >
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="mrl-section-kicker">{tool.kicker}</p>
              </div>

              <h2 className="mrl-display mt-2 text-2xl text-[var(--mrl-ink)]">
                {tool.title}
              </h2>

              <p className="mt-2 text-sm leading-relaxed text-[var(--mrl-ink-secondary)]">
                {tool.summary}
              </p>

              <div className="mt-4 flex flex-wrap gap-1.5">
                {tool.formats.map((format) => {
                  const isLimited =
                    format.includes("Read-only") ||
                    format.includes("if present");
                  return (
                    <span
                      key={format}
                      className={
                        isLimited ? "mrl-chip mrl-chip-limited" : "mrl-chip"
                      }
                    >
                      {format}
                    </span>
                  );
                })}
              </div>

              <ul className="mt-5 space-y-2 border-t border-[var(--mrl-border)] pt-4 text-xs text-[var(--mrl-ink-secondary)]">
                {tool.outputs.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <CheckIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--mrl-ink)]" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-5 pt-2">
              <Link href={tool.href} className="mrl-btn-primary">
                Open {tool.title}
                <ArrowRightIcon className="h-3.5 w-3.5" />
              </Link>
            </div>
          </article>
        ))}
      </div>

      <section
        aria-labelledby="tools-format-table-heading"
        className="border-t border-[var(--mrl-border-strong)] pt-6"
      >
        <div className="pb-3">
          <h2
            id="tools-format-table-heading"
            className="text-base font-medium text-[var(--mrl-ink)]"
          >
            Format Support by Tool
          </h2>
        </div>

        <div className="overflow-x-auto border-y border-[var(--mrl-border)]">
          <table className="w-full min-w-[640px] border-collapse text-left text-xs">
            <thead className="border-b border-[var(--mrl-border)] bg-[var(--mrl-bg)] text-[11px] font-medium tracking-wider text-[var(--mrl-ink-secondary)] uppercase">
              <tr>
                <th scope="col" className="px-5 py-3">
                  Format Group
                </th>
                <th scope="col" className="px-4 py-3">
                  Inspector
                </th>
                <th scope="col" className="px-4 py-3">
                  Cleaner
                </th>
                <th scope="col" className="px-4 py-3">
                  Compare &amp; Reports
                </th>
                <th scope="col" className="px-4 py-3">
                  Forensics
                </th>
                <th scope="col" className="px-4 py-3">
                  Provenance (C2PA)
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--mrl-border)] text-[var(--mrl-ink-secondary)]">
              <tr>
                <td className="px-5 py-3.5 font-medium text-[var(--mrl-ink)]">
                  JPEG, PNG, WebP
                </td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Full container</td>
                <td className="px-4 py-3.5">Supported (offline)</td>
              </tr>
              <tr>
                <td className="px-5 py-3.5 font-medium text-[var(--mrl-ink)]">
                  PDF &amp; DOCX
                </td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Full</td>
                <td className="px-4 py-3.5">Structural checks</td>
                <td className="px-4 py-3.5 text-[var(--mrl-ink-secondary)]">Images only</td>
              </tr>
              <tr>
                <td className="px-5 py-3.5 font-medium text-[var(--mrl-ink)]">
                  TIFF &amp; HEIC / HEIF
                </td>
                <td className="px-4 py-3.5 text-[var(--mrl-ink-secondary)]">
                  Not full workflow
                </td>
                <td className="px-4 py-3.5 text-[var(--mrl-ink-secondary)]">Unavailable</td>
                <td className="px-4 py-3.5 text-[var(--mrl-ink-secondary)]">Unavailable</td>
                <td className="px-4 py-3.5 font-medium text-[var(--mrl-ink)]">
                  Limited (Read-only headers)
                </td>
                <td className="px-4 py-3.5 text-[var(--mrl-ink-secondary)]">
                  Limited image check
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
