"use client";

import { useEffect, useRef, type MouseEvent } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { ArrowDown, ArrowRight } from "lucide-react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { AnimatedPhrase } from "@/components/home/animated-phrase";
import { StoryDocumentSection } from "@/components/home/story-document-section";
import { StoryImageSection } from "@/components/home/story-image-section";
import { StoryLimitedSection } from "@/components/home/story-limited-section";
import { StoryWorkflowSection } from "@/components/home/story-workflow-section";

const DotFieldCanvas = dynamic(
  () =>
    import("@/components/home/dot-field-canvas").then(
      (mod) => mod.DotFieldCanvas
    ),
  { ssr: false }
);

gsap.registerPlugin(ScrollTrigger);

export function EditorialHome() {
  const storyRootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const root = storyRootRef.current;
    if (!root) return;

    const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    let ctx: gsap.Context | null = null;

    const setupAnimations = () => {
      ctx?.revert();
      ctx = null;

      if (motionQuery.matches) {
        return;
      }

      ctx = gsap.context(() => {
        const mm = gsap.matchMedia();

        // Left-to-right directional editorial column reveals
        gsap.utils.toArray<HTMLElement>("[data-story-reveal]").forEach((el) => {
          const dir = el.dataset.storyLr === "right" ? 28 : -28;
          gsap.from(el, {
            x: dir,
            y: 12,
            opacity: 0,
            duration: 0.85,
            ease: "power3.out",
            clearProps: "transform",
            scrollTrigger: {
              trigger: el,
              start: "top 86%",
              toggleActions: "play none none reverse",
            },
          });
        });

        // Section 3: TIFF & HEIC/HEIF spec blocks reveal
        gsap.from("[data-limited-card]", {
          x: 24,
          opacity: 0,
          duration: 0.7,
          stagger: 0.16,
          ease: "power3.out",
          clearProps: "transform",
          scrollTrigger: {
            trigger: "#story-limited-formats",
            start: "top 80%",
            toggleActions: "play none none reverse",
          },
        });

        // Responsive scrubbed motion paths & layer separation (desktop vs mobile)
        mm.add(
          {
            isDesktop: "(min-width: 768px)",
            isMobile: "(max-width: 767px)",
          },
          (context) => {
            const { isDesktop } = context.conditions ?? {
              isDesktop: true,
              isMobile: false,
            };

            // Section 1: Left-to-right photograph slide + metadata removal morph
            gsap.from("[data-img-photo]", {
              x: isDesktop ? -34 : 0,
              y: 18,
              opacity: 0.2,
              scale: 0.965,
              duration: 0.85,
              ease: "power2.out",
              clearProps: "transform",
              scrollTrigger: {
                trigger: "#story-images",
                start: "top 84%",
                toggleActions: "play none none reverse",
              },
            });

            gsap.set("[data-img-clean-badge]", { opacity: 0, y: 10, scale: 0.96 });
            gsap.set("[data-img-connector]", {
              strokeDasharray: 240,
              strokeDashoffset: 240,
            });

            const imgTimeline = gsap.timeline({
              scrollTrigger: {
                trigger: "#story-images",
                start: "top 68%",
                end: "bottom 42%",
                scrub: 0.9,
              },
            });

            imgTimeline
              .to(
                "[data-img-connector]",
                { strokeDashoffset: 0, duration: 0.38, ease: "none" },
                0
              )
              .to(
                "[data-img-photo]",
                {
                  x: isDesktop ? 14 : 0,
                  duration: 0.55,
                  ease: "power2.inOut",
                },
                0.22
              )
              .to(
                "[data-img-tag='detach']",
                {
                  x: isDesktop ? 28 : 14,
                  opacity: 0.14,
                  stagger: 0.055,
                  duration: 0.48,
                  ease: "power2.inOut",
                },
                0.38
              )
              .to(
                "[data-img-node='detach']",
                {
                  scale: 0.35,
                  opacity: 0.15,
                  stagger: 0.04,
                  duration: 0.35,
                },
                0.38
              )
              .to(
                "[data-img-clean-badge]",
                {
                  opacity: 1,
                  y: 0,
                  scale: 1,
                  duration: 0.3,
                  ease: "power2.out",
                },
                0.7
              );

            // Section 2: PDF & DOCX specimen entry + metadata strip to comparison
            gsap.from("[data-doc-specimen]", {
              y: 26,
              opacity: 0,
              duration: 0.65,
              stagger: 0.14,
              ease: "power3.out",
              clearProps: "transform",
              scrollTrigger: {
                trigger: "#story-documents",
                start: "top 80%",
                toggleActions: "play none none reverse",
              },
            });

            const docTimeline = gsap.timeline({
              scrollTrigger: {
                trigger: "#story-documents",
                start: "top 62%",
                end: "bottom 44%",
                scrub: 0.6,
              },
            });

            docTimeline
              .to(
                "[data-doc-chip]",
                {
                  y: -6,
                  opacity: 0.32,
                  stagger: 0.06,
                  duration: 0.45,
                  ease: "power2.inOut",
                },
                0.3
              )
              .fromTo(
                "[data-doc-compare]",
                { opacity: 0.45, y: 8 },
                { opacity: 1, y: 0, duration: 0.35, ease: "power2.out" },
                0.55
              )
              .fromTo(
                "[data-doc-status]",
                { opacity: 0.35 },
                { opacity: 1, duration: 0.3 },
                0.6
              );

            // Section 4: Slow-motion cinematic workflow timeline scrub
            const rail = root.querySelector<SVGLineElement>(
              "[data-workflow-rail]"
            );
            const pulse = root.querySelector<SVGCircleElement>(
              "[data-workflow-pulse]"
            );
            const pulseRing = root.querySelector<SVGCircleElement>(
              "[data-workflow-pulse-ring]"
            );
            if (rail) {
              gsap.set(rail, {
                strokeDasharray: 1000,
                strokeDashoffset: 1000,
              });
            }

            const workflowDots = gsap.utils.toArray<HTMLElement>(
              "[data-workflow-dot]"
            );

            const workflowTimeline = gsap.timeline({
              scrollTrigger: {
                trigger: "#story-workflow",
                start: "top 78%",
                end: "bottom 48%",
                scrub: 1.35,
                onUpdate: (self) => {
                  workflowDots.forEach((dot, idx) => {
                    const threshold = 0.06 + idx * 0.16;
                    dot.dataset.active =
                      self.progress >= threshold ? "true" : "false";
                  });
                },
              },
            });

            if (rail && isDesktop) {
              workflowTimeline.to(
                rail,
                { strokeDashoffset: 0, duration: 0.9, ease: "none" },
                0
              );
            }
            if (pulse && pulseRing && isDesktop) {
              workflowTimeline.to(
                [pulse, pulseRing],
                { attr: { cx: 1000 }, duration: 0.9, ease: "none" },
                0
              );
            }

            workflowTimeline.from(
              "[data-workflow-step]",
              {
                x: isDesktop ? -16 : 0,
                y: 16,
                opacity: 0.22,
                stagger: 0.14,
                duration: 0.65,
                ease: "power2.out",
              },
              0
            );
          }
        );
      }, root);
    };

    setupAnimations();
    motionQuery.addEventListener("change", setupAnimations);

    return () => {
      motionQuery.removeEventListener("change", setupAnimations);
      ctx?.revert();
    };
  }, []);

  const handleHowItWorksClick = (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    const target = document.getElementById("story-images");
    if (!target) return;

    const reducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    const headerOffset = 68;
    const targetY =
      target.getBoundingClientRect().top + window.scrollY - headerOffset;

    if (reducedMotion) {
      window.scrollTo(0, targetY);
      return;
    }

    const startY = window.scrollY;
    const delta = targetY - startY;
    const duration = 1050;
    const startTime = performance.now();

    const step = (now: number) => {
      const elapsed = Math.min(1, (now - startTime) / duration);
      // Smooth cubic ease-in-out glide
      const eased =
        elapsed < 0.5
          ? 4 * elapsed * elapsed * elapsed
          : 1 - Math.pow(-2 * elapsed + 2, 3) / 2;
      window.scrollTo(0, startY + delta * eased);
      if (elapsed < 1) {
        window.requestAnimationFrame(step);
      }
    };

    window.requestAnimationFrame(step);
  };

  return (
    <div ref={storyRootRef} className="w-full overflow-x-clip">
      {/* Intro Hero Stage */}
      <section
        aria-labelledby="hero-heading"
        className="relative flex min-h-[calc(76vh-4rem)] w-full items-center justify-center overflow-hidden bg-[var(--mrl-bg)] sm:min-h-[calc(80vh-4rem)]"
      >
        <div className="pointer-events-none absolute inset-0 z-0 [mask-image:radial-gradient(ellipse_78%_76%_at_50%_46%,black_45%,transparent_100%)] [-webkit-mask-image:radial-gradient(ellipse_78%_76%_at_50%_46%,black_45%,transparent_100%)]">
          <DotFieldCanvas />
        </div>

        <div className="relative z-10 mx-auto flex w-full max-w-5xl flex-col items-center px-6 py-14 text-center sm:px-10 sm:py-20">
          <h1
            id="hero-heading"
            className="mrl-display max-w-4xl text-[2.75rem] leading-[1.05] tracking-[-0.03em] text-[var(--mrl-ink)] sm:text-[3.9rem] lg:text-[4.65rem]"
          >
            <AnimatedPhrase />
          </h1>

          <p className="mrl-supporting mt-6 max-w-2xl text-[1.125rem] leading-[1.65] text-[var(--mrl-ink-secondary)] sm:text-[1.25rem]">
            Inspect embedded EXIF, document, and provenance metadata, then
            generate verified clean copies before files leave your hands.
          </p>

          <div className="mt-9 flex w-full max-w-4xl flex-col items-center justify-between gap-5 border-t border-[var(--mrl-border)]/70 pt-6 sm:flex-row sm:items-center">
            <p className="text-center text-base font-bold tracking-tight sm:text-left sm:text-[1.0625rem]">
              <span className="text-[var(--mrl-ink)]">Why remove metadata? </span>
              <span className="text-[var(--mrl-accent)]">
                Stripping hidden GPS, device &amp; author tags protects your privacy.
              </span>
            </p>

            <Link
              href="/workspace"
              className="mrl-btn-primary group shrink-0 px-6 py-3"
            >
              <span>Explore Metadata Cleaner</span>
              <ArrowRight
                strokeWidth={1.5}
                aria-hidden="true"
                className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5"
              />
            </Link>
          </div>
        </div>

        <a
          href="#story-images"
          onClick={handleHowItWorksClick}
          className="absolute bottom-5 left-1/2 z-10 inline-flex -translate-x-1/2 items-center gap-1.5 rounded-[8px] px-3 py-1.5 text-[13px] font-medium tracking-[0.06em] text-[var(--mrl-ink-secondary)] uppercase transition-colors hover:text-[var(--mrl-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--mrl-accent)]"
        >
          <span>How it works</span>
          <ArrowDown strokeWidth={1.5} aria-hidden="true" className="h-3.5 w-3.5" />
        </a>
      </section>

      {/* Scroll-Driven Storytelling Sections */}
      <StoryImageSection />
      <StoryDocumentSection />
      <StoryLimitedSection />
      <StoryWorkflowSection />
    </div>
  );
}
