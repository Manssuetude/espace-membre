// « Retirer » on a resource card (EM-021): only for a member whose commission holds the
// capability of the resource's kind; the API checks it again.
import { useDeleteResource } from "../../services/hooks/useResources";
import { ResourceKind, ResourcePublicationRights } from "../../types/resource";
import { canEditResource } from "../../utils/resourceUtils";

interface RemoveResourceButtonProps {
  resourceId: string;
  kind?: ResourceKind;
  rights?: ResourcePublicationRights;
}

const RemoveResourceButton = ({ resourceId, kind, rights }: RemoveResourceButtonProps) => {
  const remove = useDeleteResource();
  if (!canEditResource(kind, rights)) return null;

  return (
    <button
      type="button"
      disabled={remove.isPending}
      onClick={() => {
        if (window.confirm("Retirer cette ressource ? Elle ne sera plus visible.")) remove.mutate(resourceId);
      }}
      className="w-full mt-2 py-2 text-sm text-gray-600 border border-gray-200 rounded-lg hover:bg-gray-50 disabled:opacity-50"
    >
      <i className="fa-solid fa-trash mr-2"></i>
      Retirer
    </button>
  );
};

export default RemoveResourceButton;
