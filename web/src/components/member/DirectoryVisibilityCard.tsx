import { useUpdateDirectoryVisibility } from "../../services/hooks/useProfile";
import { DirectoryVisibility, DirectoryVisibilityKey } from "../../types/auth";

// What the directory shows of me (EM-014). Two levels per field, hidden by default. Name,
// photo, bio, date of arrival and commissions are always shown; address, postal code and
// emergency contact never. There is no way to leave the directory.
const FIELDS: { key: DirectoryVisibilityKey; label: string }[] = [
  { key: "phone", label: "Téléphone" },
  { key: "personal_email", label: "Mail personnel" },
  { key: "city", label: "Ville" },
  { key: "birth_date", label: "Date de naissance" },
  { key: "job_title", label: "Métier" },
  { key: "links", label: "Liens" },
  { key: "cv_url", label: "CV" },
];

interface DirectoryVisibilityCardProps {
  visibility?: DirectoryVisibility | null;
}

const DirectoryVisibilityCard = ({ visibility }: DirectoryVisibilityCardProps) => {
  const update = useUpdateDirectoryVisibility();

  return (
    <div className="bg-white/90 backdrop-blur-xl rounded-2xl shadow-lg border border-gray-200/50 p-6">
      <h3 className="text-lg font-semibold text-gray-900 mb-2 flex items-center">
        <i className="fa-solid fa-address-book mr-3 text-gray-600"></i>
        Visibilité dans l&apos;annuaire
      </h3>
      <p className="text-sm text-gray-500 mb-4">
        Votre nom, votre photo, votre bio, votre date d&apos;arrivée et vos commissions sont toujours visibles des
        membres. Votre adresse et votre contact d&apos;urgence ne le sont jamais.
      </p>
      <div className="space-y-2">
        {FIELDS.map(({ key, label }) => {
          const visible = visibility?.[key] === true;
          return (
            <label key={key} className="flex items-center justify-between gap-3 text-sm text-gray-700">
              <span>{label}</span>
              <span className="flex items-center gap-2">
                <span className="text-xs text-gray-500">{visible ? "Visible" : "Masqué"}</span>
                <input
                  type="checkbox"
                  className="h-4 w-4 accent-primary"
                  checked={visible}
                  disabled={update.isPending}
                  onChange={(e) => update.mutate({ [key]: e.target.checked })}
                  aria-label={`${label} visible dans l'annuaire`}
                />
              </span>
            </label>
          );
        })}
      </div>
    </div>
  );
};

export default DirectoryVisibilityCard;
