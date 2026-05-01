import { useEffect, useState } from 'react';

// First-time user tour. Renders a centered modal with 4 steps walking the
// user through the core Helix workflow: pick a condition → set a design
// goal → pick a starting drug → run a review. Uses localStorage to track
// completion so it only fires once per user.

const ONBOARDING_KEY = 'helix_onboarding_v1';

interface Step {
  title: string;
  body: string;
  cta?: string;
}

const STEPS: Step[] = [
  {
    title: 'Welcome to Helix',
    body:
      'Helix is a precision medicine platform for exploring variants, targets, and therapeutic candidates. This short tour takes about 30 seconds and shows you the core workflow.',
    cta: 'Next',
  },
  {
    title: '1 — Pick a condition or patient',
    body:
      'Open the Chat page and tell Helix what you are working on — "patient has BRCA1 variant" or "designing for EGFR lung cancer". The chat pulls curated guidance from ClinVar and CPIC so you get real clinical context, not hallucinated answers.',
    cta: 'Next',
  },
  {
    title: '2 — Set a design goal',
    body:
      'Open the Designer and build a goal from chips: condition, target, effect, avoid, prefer. Adding a condition auto-suggests safe defaults. When you pick "Start from known drug", Helix ranks 3–5 FDA starting points for you.',
    cta: 'Next',
  },
  {
    title: '3 — Iterate and review',
    body:
      'Use slash commands in the Designer: /score, /dock, /admet, /iterate. When you have a candidate, run /review to get pharma, safety, synthesis, and novelty reports from specialized subagents — all in parallel.',
    cta: 'Got it',
  },
];

interface Props {
  onDismiss?: () => void;
}

export function OnboardingTour({ onDismiss }: Props) {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState(0);

  useEffect(() => {
    try {
      if (!localStorage.getItem(ONBOARDING_KEY)) setOpen(true);
    } catch {
      /* private mode */
    }
  }, []);

  function finish() {
    try {
      localStorage.setItem(ONBOARDING_KEY, new Date().toISOString());
    } catch {
      /* ignore */
    }
    setOpen(false);
    onDismiss?.();
  }

  function next() {
    if (step < STEPS.length - 1) setStep(step + 1);
    else finish();
  }

  if (!open) return null;
  const current = STEPS[step];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="onboarding-title"
    >
      <div className="w-full max-w-md bg-white rounded-xl shadow-2xl overflow-hidden">
        <div className="px-6 py-5 border-b border-gray-100">
          <div className="flex items-center justify-between">
            <h2
              id="onboarding-title"
              className="text-lg font-semibold text-gray-900"
            >
              {current.title}
            </h2>
            <button
              type="button"
              onClick={finish}
              className="text-gray-400 hover:text-gray-700 -mr-1"
              aria-label="Dismiss onboarding"
            >
              <svg
                className="w-5 h-5"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </button>
          </div>
        </div>
        <div className="px-6 py-5 text-sm text-gray-700 leading-relaxed">
          {current.body}
        </div>
        <div className="px-6 py-4 border-t border-gray-100 flex items-center justify-between">
          <div className="flex gap-1.5" aria-label="Step progress">
            {STEPS.map((_, i) => (
              <span
                key={i}
                className={`h-1.5 w-8 rounded-full ${
                  i === step
                    ? 'bg-blue-500'
                    : i < step
                    ? 'bg-blue-200'
                    : 'bg-gray-200'
                }`}
                aria-current={i === step ? 'step' : undefined}
              />
            ))}
          </div>
          <div className="flex items-center gap-2">
            {step > 0 && (
              <button
                type="button"
                onClick={() => setStep(step - 1)}
                className="text-xs text-gray-600 hover:text-gray-900 px-2 py-1"
              >
                Back
              </button>
            )}
            <button
              type="button"
              onClick={next}
              className="text-xs font-medium px-4 py-2 rounded-md bg-blue-500 text-white hover:bg-blue-600"
              autoFocus
            >
              {current.cta || 'Next'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
