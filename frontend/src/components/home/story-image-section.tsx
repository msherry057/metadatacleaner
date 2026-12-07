import Image from "next/image";
import editorialPhoto from "../../../public/images/editorial-photo.jpg";

const IMAGE_METADATA_TAGS = [
  {
    code: "EXIF",
    detail: "Nikon Z8 · 35mm f/1.8",
    anchorTop: "24%",
    anchorLeft: "28%",
    detach: true,
  },
  {
    code: "GPS",
    detail: "31.5204 N, 74.3587 E",
    anchorTop: "36%",
    anchorLeft: "66%",
    detach: true,
  },
  {
    code: "IPTC",
    detail: "Creator · Studio Archive",
    anchorTop: "52%",
    anchorLeft: "36%",
    detach: true,
  },
  {
    code: "XMP",
    detail: "Edit history · 4 saved states",
    anchorTop: "66%",
    anchorLeft: "60%",
    detach: true,
  },
  {
    code: "Software",
    detail: "Capture Studio 14.2",
    anchorTop: "79%",
    anchorLeft: "42%",
    detach: true,
  },
  {
    code: "ICC Profile",
    detail: "Display P3 · Optional retention",
    anchorTop: "86%",
    anchorLeft: "76%",
    detach: false,
  },
] as const;

export function StoryImageSection() {
  return (
    <section
      id="story-images"
      aria-labelledby="story-images-heading"
      data-testid="story-section-images"
      className="relative bg-[var(--mrl-bg)] py-14 sm:py-20 lg:py-24"
    >
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-14">
          {/* Editorial Left Column (glides left -> right on scroll) */}
          <div className="space-y-5 lg:col-span-5" data-story-reveal data-story-lr="left">
            <p className="mrl-section-kicker tracking-[0.12em]">
              01 · Image Metadata
            </p>
            <h2
              id="story-images-heading"
              className="mrl-display text-3xl leading-[1.06] tracking-[-0.025em] text-[var(--mrl-ink)] sm:text-[2.65rem] lg:text-[3.05rem]"
            >
              Inspect. Understand. Clean.
            </h2>
            <p className="mrl-supporting max-w-md text-base leading-[1.68] text-[var(--mrl-ink-secondary)] sm:text-[1.125rem]">
              Read embedded EXIF, XMP, IPTC, GPS, camera, software, and color
              profile data on JPEG, PNG, and WebP files. Remove identifying
              metadata through pixel re-encoding, with optional ICC profile
              retention.
            </p>
          </div>

          {/* Left-to-Right Cinematic Morph Stage */}
          <div className="lg:col-span-7">
            <div className="relative mx-auto max-w-2xl">
              <div className="grid items-center gap-6 md:grid-cols-12">
                {/* Photograph Frame sliding cleanly into focus */}
                <div
                  data-img-photo
                  className="relative overflow-hidden rounded-[8px] border border-[var(--mrl-border-strong)] bg-[var(--mrl-surface)] md:col-span-7"
                >
                  <div className="flex items-center justify-between border-b border-[var(--mrl-border)] bg-[var(--mrl-surface)] px-3.5 py-2 text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                    <span className="font-medium text-[var(--mrl-ink)]">
                      IMG_4821.jpg
                    </span>
                    <span>960 x 720 px</span>
                  </div>

                  <div className="relative aspect-[4/3] w-full overflow-hidden">
                    <Image
                      src={editorialPhoto}
                      alt="Architectural concrete pavilion photograph illustrating embedded image metadata inspection and cleaning"
                      unoptimized
                      className="h-full w-full object-cover"
                    />

                    {/* Subtle coordinate reticle nodes synced with metadata callouts */}
                    {IMAGE_METADATA_TAGS.map((tag) => (
                      <span
                        key={tag.code}
                        aria-hidden="true"
                        data-img-node={tag.detach ? "detach" : "retain"}
                        style={{ top: tag.anchorTop, left: tag.anchorLeft }}
                        className={`absolute h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-white ${
                          tag.detach ? "bg-[var(--mrl-ink)]" : "bg-[var(--mrl-accent)]"
                        }`}
                      />
                    ))}

                    {/* Clean post-strip confirmation overlay appearing near end of scroll timeline */}
                    <div
                      data-img-clean-badge
                      className="pointer-events-none absolute right-3 bottom-3 inline-flex items-center gap-1.5 rounded-[8px] border border-[var(--mrl-accent)]/40 bg-[var(--mrl-surface-glass)] px-3 py-1 text-xs font-medium text-[var(--mrl-ink)] backdrop-blur-xs"
                    >
                      <span className="h-1.5 w-1.5 rounded-full bg-[var(--mrl-accent)]" />
                      <span>Cleaned copy · 0 identifying fields</span>
                    </div>
                  </div>
                </div>

                {/* Connected Unboxed Metadata Pipeline List (Right) */}
                <div className="relative md:col-span-5" data-img-clean-stage>
                  {/* Continuous timeline SVG spine on desktop */}
                  <svg
                    viewBox="0 0 28 240"
                    fill="none"
                    aria-hidden="true"
                    className="pointer-events-none absolute top-3 -left-6 hidden h-[calc(100%-1.5rem)] w-6 md:block"
                  >
                    <path
                      data-img-connector
                      d="M0 24H14V216H28"
                      stroke="var(--mrl-accent)"
                      strokeOpacity="0.6"
                      strokeWidth="1.35"
                      strokeDasharray="4 4"
                    />
                  </svg>

                  <div className="divide-y divide-[var(--mrl-border)] border-y border-[var(--mrl-border)]">
                    {IMAGE_METADATA_TAGS.map((tag) => (
                      <div
                        key={tag.code}
                        data-img-tag={tag.detach ? "detach" : "retain"}
                        className="flex items-baseline justify-between gap-3 py-2.5 text-sm"
                      >
                        <span
                          className={`font-medium tracking-tight ${
                            tag.detach
                              ? "text-[var(--mrl-ink)]"
                              : "text-[var(--mrl-accent)]"
                          }`}
                        >
                          {tag.code}
                        </span>
                        <span className="truncate text-xs tabular-nums text-[var(--mrl-ink-secondary)]">
                          {tag.detail}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
