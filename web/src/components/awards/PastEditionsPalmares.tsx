import { PalmaresCategory } from "../../types/award";
import AwardWinnerCard from "./AwardWinnerCard";

interface PastEditionsPalmaresProps {
  prizes: PalmaresCategory[];
  currentYear?: number;
}

// Palmarès of the past editions, the most recent year first. The edition in progress has
// its own section on the page, so its prizes are left out here.
const PastEditionsPalmares = ({ prizes, currentYear }: PastEditionsPalmaresProps) => {
  const past = prizes.filter((p) => p.editionYear !== currentYear);
  const years = [...new Set(past.map((p) => p.editionYear))].sort((a, b) => b - a);
  if (years.length === 0) return null;

  return (
    <section className="space-y-6">
      <h2 className="text-xl font-bold text-gray-900">Éditions précédentes</h2>
      {years.map((year) => (
        <div key={year} className="space-y-3">
          <h3 className="text-lg font-semibold text-gray-700">Palmarès {year}</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {past
              .filter((p) => p.editionYear === year)
              .map((prize) => (
                <AwardWinnerCard
                  key={prize.id}
                  category={{
                    id: prize.id,
                    name: prize.name,
                    description: prize.description,
                    icon: prize.icon,
                    isCoWinner: prize.isCoWinner,
                    winners: prize.winners.map((w) => ({ id: w.id, name: w.name })),
                    finalists: [],
                  }}
                  revealed
                  animate={false}
                />
              ))}
          </div>
        </div>
      ))}
    </section>
  );
};

export default PastEditionsPalmares;
