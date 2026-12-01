import { PreparationCategoryItem } from "../../types/award";

interface VoteTallyProps {
  categories: PreparationCategoryItem[];
}

/**
 * Per-finalist vote count for every category awaiting the ceremony.
 * Organizers only, once the vote is closed (the preparation endpoint enforces both).
 */
const VoteTally = ({ categories }: VoteTallyProps) => {
  return (
    <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
      <div className="flex items-center justify-between mb-1">
        <h2 className="font-bold text-gray-900">3. Décompte des votes</h2>
        <span className="text-xs text-gray-400">
          <i className="fa-solid fa-lock mr-1"></i>
          Organisateurs uniquement
        </span>
      </div>
      <p className="text-xs text-gray-500 mb-4">
        Les membres ne verront ces chiffres qu'à la publication des résultats.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {categories.map((category) => {
          const total = category.candidates.reduce((sum, c) => sum + c.votes, 0);
          const top = Math.max(0, ...category.candidates.map((c) => c.votes));
          const ranked = [...category.candidates].sort((a, b) => b.votes - a.votes);
          return (
            <div key={category.id} className="border border-gray-100 rounded-xl p-3">
              <div className="flex items-center justify-between mb-2">
                <p className="text-sm font-medium text-gray-900 truncate">
                  {category.icon} {category.name}
                </p>
                <span className="text-xs text-gray-500 flex-shrink-0 ml-2">
                  {total} vote{total > 1 ? "s" : ""}
                </span>
              </div>
              <ul className="space-y-2">
                {ranked.map((candidate) => {
                  const percentage = total > 0 ? Math.round((candidate.votes / total) * 1000) / 10 : 0;
                  const isLeading = total > 0 && candidate.votes === top;
                  return (
                    <li key={candidate.id}>
                      <div className="flex items-center justify-between text-sm mb-1">
                        <span className={`truncate ${isLeading ? "font-semibold text-gray-900" : "text-gray-700"}`}>
                          {isLeading && <i className="fa-solid fa-crown text-award-gold mr-1.5"></i>}
                          {candidate.name}
                        </span>
                        <span className="text-gray-600 flex-shrink-0 ml-2 tabular-nums">
                          {candidate.votes} · {percentage}%
                        </span>
                      </div>
                      <div className="h-1.5 bg-gray-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${isLeading ? "bg-award-gold" : "bg-gray-300"}`}
                          style={{ width: `${percentage}%` }}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default VoteTally;
