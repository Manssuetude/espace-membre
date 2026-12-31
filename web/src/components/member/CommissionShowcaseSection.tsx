import { CommissionObjectiveStatus, CommissionShowcase } from "../../types/commission";

const STATUS_LABELS: Record<CommissionObjectiveStatus, { label: string; className: string }> = {
  open: { label: "En cours", className: "bg-blue-50 text-blue-700" },
  reached: { label: "Atteint", className: "bg-green-50 text-green-700" },
  missed: { label: "Non atteint", className: "bg-orange-50 text-orange-700" },
  dropped: { label: "Abandonné", className: "bg-gray-100 text-gray-600" },
};

/** Objectives of the most recent year that has some (the API sorts them by year, newest first). */
const latestObjectives = (showcase: CommissionShowcase) => {
  const year = showcase.objectives[0]?.year;
  return { year, objectives: showcase.objectives.filter((o) => o.year === year) };
};

interface Props {
  showcase?: CommissionShowcase;
}

/** What the commission does, its Drive links and its objectives (EM-015, written in the EB). */
const CommissionShowcaseSection = ({ showcase }: Props) => {
  if (!showcase) return null;
  const { year, objectives } = latestObjectives(showcase);
  if (!showcase.activities && showcase.media.length === 0 && objectives.length === 0) return null;

  return (
    <section className="bg-white rounded-2xl shadow-lg border border-gray-200 p-4 sm:p-6 space-y-6">
      {showcase.activities && (
        <div>
          <h2 className="text-lg font-semibold text-gray-900 mb-2">Ce que fait la commission</h2>
          <p className="text-gray-700 leading-relaxed whitespace-pre-line">{showcase.activities}</p>
        </div>
      )}

      {showcase.media.length > 0 && (
        <div>
          <h2 className="text-lg font-semibold text-gray-900 mb-2">Médias</h2>
          <ul className="space-y-2">
            {showcase.media.map((media) => (
              <li key={media.url}>
                <a
                  href={media.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 text-accent hover:underline"
                >
                  <i className="fa-brands fa-google-drive" aria-hidden="true"></i>
                  {media.title}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      {objectives.length > 0 && (
        <div>
          <h2 className="text-lg font-semibold text-gray-900 mb-2">Objectifs {year}</h2>
          <ul className="space-y-2">
            {objectives.map((objective) => {
              const status = STATUS_LABELS[objective.status] ?? STATUS_LABELS.open;
              return (
                <li key={objective.id} className="flex items-start justify-between gap-3">
                  <span className="text-gray-700">{objective.title}</span>
                  <span className={`text-xs font-medium px-2 py-1 rounded-full whitespace-nowrap ${status.className}`}>
                    {status.label}
                  </span>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </section>
  );
};

export default CommissionShowcaseSection;
