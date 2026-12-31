import { CommissionWithSnakeCaseFallback } from "../../../types/commission";
import { leaderNames } from "../../../utils/commissionUtils";

interface CommissionApplyModalProps {
  commission: CommissionWithSnakeCaseFallback;
  reason: string;
  pending: boolean;
  onReasonChange: (reason: string) => void;
  onClose: () => void;
  onSubmit: () => void;
  /** The commission page has its own title and does not repeat the leaders. */
  title?: string;
  showLeaders?: boolean;
}

/** The member's application to a commission, with its motivation (10 characters at least). */
const CommissionApplyModal = ({
  commission,
  reason,
  pending,
  onReasonChange,
  onClose,
  onSubmit,
  title = "Candidater à une commission",
  showLeaders = true,
}: CommissionApplyModalProps) => (
  <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
    <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
      <div className="p-6 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <h3 className="text-xl font-bold text-gray-900">{title}</h3>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 transition-colors">
            <i className="fa-solid fa-xmark text-xl"></i>
          </button>
        </div>
      </div>

      <div className="p-6">
        <div className="bg-gradient-to-br from-primary/5 to-red-50 rounded-xl p-4 mb-6">
          <h4 className="font-semibold text-gray-900 mb-1">{commission.name}</h4>
          {commission.description && (
            <p className="text-sm text-gray-600 whitespace-pre-line">{commission.description}</p>
          )}
          {showLeaders && leaderNames(commission) && (
            <p className="text-sm text-gray-500 mt-2">
              <i className="fa-solid fa-crown text-yellow-500 mr-1"></i>
              {(commission.leaders ?? []).length > 1 ? "Leaders" : "Leader"}: {leaderNames(commission)}
            </p>
          )}
        </div>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Motivation <span className="text-red-500">*</span>
            </label>
            <textarea
              value={reason}
              onChange={(e) => onReasonChange(e.target.value)}
              rows={5}
              className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-primary/50 focus:border-primary outline-none transition-all resize-none"
              placeholder="Expliquez pourquoi vous souhaitez rejoindre cette commission et ce que vous pouvez y apporter (minimum 10 caractères)..."
            />
            <p className="text-xs text-gray-500 mt-1">{reason.length} / 2000 caractères (minimum 10)</p>
          </div>
        </div>
      </div>

      <div className="p-6 border-t border-gray-200 flex items-center justify-end gap-3">
        <button onClick={onClose} className="px-4 py-2 text-gray-600 hover:text-gray-800 transition-colors">
          Annuler
        </button>
        <button
          onClick={onSubmit}
          disabled={reason.trim().length < 10 || pending}
          className="px-6 py-2 bg-primary text-white font-medium rounded-xl hover:bg-primary/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
        >
          {pending ? (
            <>
              <i className="fa-solid fa-spinner fa-spin"></i>
              Envoi...
            </>
          ) : (
            <>
              <i className="fa-solid fa-paper-plane"></i>
              Envoyer ma candidature
            </>
          )}
        </button>
      </div>
    </div>
  </div>
);

export default CommissionApplyModal;
