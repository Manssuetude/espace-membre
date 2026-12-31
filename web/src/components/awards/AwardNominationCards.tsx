import SearchableDropdown from "../SearchableDropdown";
import { AwardCategory } from "../../types/award";

interface Option {
  value: string;
  label: string;
}

/** A commission prize during nominations: every active commission is nominated. */
export const AwardCommissionCard = ({ category, commissions }: { category: AwardCategory; commissions: Option[] }) => (
  <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
    <div className="flex items-center gap-3 mb-2">
      <span className="text-2xl">{category.icon}</span>
      <div>
        <h3 className="font-fraunces font-bold text-gray-900">{category.name}</h3>
        {category.description && <p className="text-sm text-gray-500 mt-1">{category.description}</p>}
      </div>
    </div>
    <p className="text-sm text-gray-600 mb-2">
      Toutes les commissions actives sont nominées d'office. Rendez-vous au vote !
    </p>
    <div className="flex flex-wrap gap-1.5">
      {commissions.map((o) => (
        <span key={o.value} className="bg-gray-100 text-gray-700 text-xs font-medium px-2.5 py-1 rounded-full">
          {o.label}
        </span>
      ))}
    </div>
  </div>
);

interface AwardNominationCardProps {
  category: AwardCategory;
  options: Option[];
  selection: string;
  pending: boolean;
  onSelect: (value: string) => void;
  onNominate: (nomineeId: string) => void;
  onRemove: (nomineeId: string) => void;
  onOpenSheet: () => void;
}

/** A member prize during nominations: the member's proposals and the form to add one. */
export const AwardNominationCard = ({
  category,
  options,
  selection,
  pending,
  onSelect,
  onNominate,
  onRemove,
  onOpenSheet,
}: AwardNominationCardProps) => (
  <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
    <div className="flex items-center gap-3 mb-2">
      <span className="text-2xl">{category.icon}</span>
      <div>
        <h3 className="font-fraunces font-bold text-gray-900">{category.name}</h3>
        {category.description && <p className="text-sm text-gray-500 mt-1">{category.description}</p>}
        {category.myNominations.length > 0 && (
          <span className="text-xs text-success font-medium">{category.myNominations.length} proposition(s)</span>
        )}
      </div>
    </div>

    <div className="flex flex-wrap gap-1.5 mb-2">
      {category.myNominations.map((n) => {
        const id = n.nominatedUserId || n.nominatedCommissionId || "";
        return (
          <span
            key={id}
            className="inline-flex items-center gap-1.5 bg-primary/10 text-primary text-xs font-medium px-2.5 py-1 rounded-full"
          >
            {n.name}
            <button onClick={() => onRemove(id)} aria-label={`Retirer ${n.name}`}>
              <i className="fa-solid fa-xmark"></i>
            </button>
          </span>
        );
      })}
    </div>

    {/* Desktop inline form */}
    <div className="hidden md:block space-y-2">
      <SearchableDropdown
        value={selection}
        onChange={onSelect}
        options={options.filter(
          (o) => !category.myNominations.some((n) => (n.nominatedUserId || n.nominatedCommissionId) === o.value),
        )}
        placeholder={category.targetType === "member" ? "Rechercher un membre..." : "Rechercher une commission..."}
        allowCustom={false}
      />
      <button
        onClick={() => selection && onNominate(selection)}
        disabled={!selection || pending}
        className="w-full py-2 rounded-xl bg-primary text-white text-sm font-medium disabled:opacity-40"
      >
        Proposer
      </button>
    </div>

    {/* Mobile: open the bottom sheet */}
    <button
      onClick={onOpenSheet}
      className="md:hidden w-full py-3 min-h-[44px] rounded-xl bg-primary text-white text-sm font-medium"
    >
      Proposer
    </button>
  </div>
);
