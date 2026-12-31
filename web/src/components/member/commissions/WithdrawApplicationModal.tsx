interface WithdrawApplicationModalProps {
  pending: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

/** Confirmation before the member withdraws a pending application. */
const WithdrawApplicationModal = ({ pending, onClose, onConfirm }: WithdrawApplicationModalProps) => (
  <div className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
    <div className="bg-white rounded-2xl shadow-2xl w-full max-w-md">
      <div className="p-6">
        <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
          <i className="fa-solid fa-triangle-exclamation text-red-500 text-2xl"></i>
        </div>
        <h3 className="text-xl font-bold text-gray-900 text-center mb-2">Retirer votre candidature ?</h3>
        <p className="text-gray-600 text-center">
          Êtes-vous sûr de vouloir retirer votre candidature ? Cette action est irréversible.
        </p>
      </div>

      <div className="p-6 border-t border-gray-200 flex items-center justify-center gap-3">
        <button onClick={onClose} className="px-4 py-2 text-gray-600 hover:text-gray-800 transition-colors">
          Annuler
        </button>
        <button
          onClick={onConfirm}
          disabled={pending}
          className="px-6 py-2 bg-red-500 text-white font-medium rounded-xl hover:bg-red-600 transition-colors disabled:opacity-50 flex items-center gap-2"
        >
          {pending ? (
            <>
              <i className="fa-solid fa-spinner fa-spin"></i>
              Retrait...
            </>
          ) : (
            <>
              <i className="fa-solid fa-xmark"></i>
              Retirer
            </>
          )}
        </button>
      </div>
    </div>
  </div>
);

export default WithdrawApplicationModal;
