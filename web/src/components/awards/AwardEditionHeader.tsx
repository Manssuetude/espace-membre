import { Link } from "react-router-dom";
import { AwardEditionPhase, AwardSettings } from "../../types/award";
import { AWARD_EDITION_PHASE_LABELS } from "../../utils/awardStatus";

const STEPS = ["Nominations", "Sélection des finalistes", "Vote", "Cérémonie", "Palmarès"];

export const CeremonyLine = ({ settings }: { settings: AwardSettings | undefined }) => {
  if (!settings?.ceremonySession) return null;
  const session = settings.ceremonySession;
  return (
    <p className="text-sm text-award-gold-light">
      Cérémonie : {session.title}
      {session.location ? ` · ${session.location}` : ""}
      {" — "}
      <Link to={`/sessions/${session.id}`} className="underline hover:text-award-gold">
        voir la séance
      </Link>
    </p>
  );
};

interface AwardEditionHeaderProps {
  phase: AwardEditionPhase;
  year: number | undefined;
  stepIndex: number;
  showStepper: boolean;
  settings: AwardSettings | undefined;
}

/** The edition's header after the teasing: its step out of 5 and the ceremony. */
const AwardEditionHeader = ({ phase, year, stepIndex, showStepper, settings }: AwardEditionHeaderProps) => (
  <div className="bg-award-ink rounded-2xl p-6 text-white shadow-lg space-y-3">
    <div>
      <p className="text-xs text-award-gold-light uppercase tracking-wide">
        Édition {year} {showStepper && `· Étape ${stepIndex} sur 5`}
      </p>
      <h1 className="font-fraunces text-2xl font-bold mt-1">{AWARD_EDITION_PHASE_LABELS[phase]}</h1>
    </div>
    {showStepper && (
      <div className="hidden md:flex items-center gap-2 pt-2 border-t border-white/10">
        {STEPS.map((step, i) => (
          <div
            key={step}
            className={`flex-1 text-center text-xs py-2 border-t-2 ${
              i + 1 === stepIndex
                ? "border-award-gold text-award-gold-light font-medium"
                : "border-white/10 text-white/40"
            }`}
          >
            {step}
          </div>
        ))}
      </div>
    )}
    <CeremonyLine settings={settings} />
  </div>
);

export default AwardEditionHeader;
