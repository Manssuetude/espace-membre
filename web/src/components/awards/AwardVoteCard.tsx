import { AwardCategory } from "../../types/award";

interface AwardVoteCardProps {
  category: AwardCategory;
  selection: string | undefined;
  confirming: boolean;
  onSelect: (candidateId: string) => void;
  onAskConfirm: () => void;
  onConfirm: () => void;
  onCancel: () => void;
}

/** One prize during the vote: the finalists, then a confirmation, since a vote is final. */
const AwardVoteCard = ({
  category,
  selection,
  confirming,
  onSelect,
  onAskConfirm,
  onConfirm,
  onCancel,
}: AwardVoteCardProps) => (
  <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
    <div className="flex items-start justify-between mb-3">
      <div className="flex items-center gap-3">
        <span className="text-2xl">{category.icon}</span>
        <div>
          <h3 className="font-fraunces font-bold text-gray-900">{category.name}</h3>
          {category.description && <p className="text-sm text-gray-500 mt-1">{category.description}</p>}
        </div>
      </div>
      {category.myVote && (
        <span className="text-success text-xs font-medium flex items-center gap-1">
          <i className="fa-solid fa-check-circle"></i> Voté
        </span>
      )}
    </div>

    {category.myVote ? (
      <p className="text-sm text-gray-500">Vote enregistré.</p>
    ) : confirming ? (
      <div role="alertdialog" className="border-2 border-award-gold rounded-xl p-4 space-y-3">
        <p className="text-sm font-medium text-gray-900">
          Confirmer votre vote pour {category.finalists?.find((f) => f.id === selection)?.name} ?
        </p>
        <p className="text-xs text-gray-500">Votre vote est définitif.</p>
        <div className="flex gap-2">
          <button onClick={onConfirm} className="flex-1 py-2 rounded-xl bg-primary text-white text-sm font-medium">
            Confirmer
          </button>
          <button onClick={onCancel} className="flex-1 py-2 rounded-xl bg-gray-100 text-gray-700 text-sm font-medium">
            Revenir
          </button>
        </div>
      </div>
    ) : (
      <>
        <div className="space-y-1.5" role="radiogroup" aria-label={`Finalistes pour ${category.name}`}>
          {category.finalists?.map((candidate) => (
            <button
              key={candidate.id}
              role="radio"
              aria-checked={selection === candidate.id}
              onClick={() => onSelect(candidate.id)}
              className={`w-full min-h-[44px] text-left px-3 py-2 rounded-xl border text-sm transition-all ${
                selection === candidate.id
                  ? "border-primary bg-primary/5 font-medium text-primary"
                  : "border-gray-200 text-gray-700"
              }`}
            >
              {candidate.name}
            </button>
          ))}
        </div>
        <button
          onClick={onAskConfirm}
          disabled={!selection}
          className="w-full mt-3 py-2 rounded-xl bg-primary text-white text-sm font-medium disabled:opacity-40"
        >
          Valider mon vote
        </button>
      </>
    )}
  </div>
);

export default AwardVoteCard;
