// Publication of a resource by a commission that holds the capability (EM-021): attached
// to a session, visible at once. Replaces the former proposal modal (no validation).
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { usePublishResource } from "../../services/hooks/useResources";
import { useSessions } from "../../services/hooks/useSessions";
import { ResourceKind, ResourcePublicationRights } from "../../types/resource";
import { Session } from "../../types/session";
import ResourceBasicInfo from "../admin/ResourceBasicInfo";
import ResourceLinkSections from "../admin/ResourceLinkSections";
import ResourceTypeSelector from "../admin/ResourceTypeSelector";
import { EMPTY_RESOURCE_FORM, ResourceType, resourceFormErrors, resourceLink } from "./resourceForm";

interface PublishResourceModalProps {
  isOpen: boolean;
  onClose: () => void;
  rights: ResourcePublicationRights;
}

const KIND_LABELS: Record<ResourceKind, string> = {
  session_resource: "Ressource de séance",
  minutes: "Compte rendu",
};

const sessionLabel = (session: Session) =>
  `${session.title} · ${
    session.date
      ? new Date(session.date).toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })
      : "Date non définie"
  }`;

const useSelectableSessions = () => {
  const upcoming = useSessions({ status: "upcoming", limit: 10 });
  const past = useSessions({ status: "completed", limit: 10 });
  const sessions = useMemo(
    () =>
      [...(upcoming.data?.data || []), ...(past.data?.data || [])].sort(
        (a, b) => new Date(b.date || 0).getTime() - new Date(a.date || 0).getTime(),
      ),
    [upcoming.data, past.data],
  );
  return { sessions, isLoading: upcoming.isLoading || past.isLoading };
};

const PublishResourceModal = ({ isOpen, onClose, rights }: PublishResourceModalProps) => {
  const kinds = (Object.keys(KIND_LABELS) as ResourceKind[]).filter((kind) =>
    kind === "minutes" ? rights.canPublishMinutes : rights.canPublishResources,
  );
  const [kind, setKind] = useState<ResourceKind | "">("");
  const [sessionId, setSessionId] = useState("");
  const [resourceType, setResourceType] = useState<ResourceType>("");
  const [formData, setFormData] = useState(EMPTY_RESOURCE_FORM);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const { sessions, isLoading } = useSelectableSessions();
  const publish = usePublishResource();
  const selectedKind = kind || kinds[0];

  const handleClose = () => {
    setKind("");
    setSessionId("");
    setResourceType("");
    setFormData(EMPTY_RESOURCE_FORM);
    setErrors({});
    onClose();
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!resourceType) {
      toast.error("Veuillez sélectionner un type de ressource");
      return;
    }
    if (!sessionId) {
      toast.error("Une ressource est toujours rattachée à une séance");
      return;
    }
    const newErrors = resourceFormErrors(resourceType, formData);
    setErrors(newErrors);
    if (Object.keys(newErrors).length > 0) return;
    publish.mutate(
      {
        title: formData.title,
        description: formData.description,
        type: resourceType,
        link: resourceLink(resourceType, formData),
        sessionId,
        kind: selectedKind,
        ...(resourceType === "folder" && formData.folderDescription
          ? { folderDescription: formData.folderDescription }
          : {}),
      },
      { onSuccess: handleClose },
    );
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 flex items-center justify-center p-4"
      onClick={handleClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl max-w-3xl w-full max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 bg-white border-b border-gray-200 p-4 sm:p-6 flex items-center justify-between z-10">
          <div>
            <h2 className="text-xl sm:text-2xl font-bold bg-gradient-to-r from-primary to-secondary bg-clip-text text-transparent">
              Publier une ressource
            </h2>
            <p className="text-xs sm:text-sm text-gray-600 mt-1">Visible tout de suite par les membres</p>
          </div>
          <button
            onClick={handleClose}
            aria-label="Fermer"
            className="w-10 h-10 flex items-center justify-center rounded-full hover:bg-gray-100 transition-all"
          >
            <i className="fa-solid fa-times text-gray-400 text-xl"></i>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-4 sm:p-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-6">
            {kinds.length > 1 && (
              <label className="block text-sm font-medium text-gray-700">
                Nature
                <select
                  value={selectedKind}
                  onChange={(e) => setKind(e.target.value as ResourceKind)}
                  className="mt-1 w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
                >
                  {kinds.map((value) => (
                    <option key={value} value={value}>
                      {KIND_LABELS[value]}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="block text-sm font-medium text-gray-700">
              Séance
              <select
                value={sessionId}
                onChange={(e) => setSessionId(e.target.value)}
                disabled={isLoading}
                className="mt-1 w-full px-3 py-2 border border-gray-300 rounded-xl text-sm bg-white"
              >
                <option value="">{isLoading ? "Chargement des séances..." : "Choisir une séance"}</option>
                {sessions.map((session) => (
                  <option key={session.id} value={session.id}>
                    {sessionLabel(session)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <ResourceTypeSelector
            resourceType={resourceType}
            onTypeChange={(type) => {
              setResourceType(type);
              setErrors({});
            }}
            error={!resourceType ? "Veuillez sélectionner un type de ressource" : undefined}
          />

          <ResourceBasicInfo
            title={formData.title}
            description={formData.description}
            onTitleChange={(value) => setFormData({ ...formData, title: value })}
            onDescriptionChange={(value) => setFormData({ ...formData, description: value })}
            titleError={errors.title}
            descriptionError={errors.description}
          />

          <ResourceLinkSections
            resourceType={resourceType}
            formData={formData}
            onFormDataChange={(data) => setFormData({ ...formData, ...data })}
            errors={errors}
          />

          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-end gap-3 pt-6 mt-6 border-t border-gray-200">
            <button
              type="button"
              onClick={handleClose}
              className="px-6 py-3 bg-gray-100 hover:bg-gray-200 text-gray-700 font-medium rounded-xl transition-all"
            >
              Annuler
            </button>
            <button
              type="submit"
              disabled={publish.isPending || !resourceType || !sessionId}
              className="px-6 py-3 bg-gradient-to-r from-primary to-red-500 text-white font-semibold rounded-xl hover:shadow-lg hover:shadow-primary/30 transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center"
            >
              <i className={`fa-solid ${publish.isPending ? "fa-spinner fa-spin" : "fa-paper-plane"} mr-2`}></i>
              {publish.isPending ? "Publication..." : "Publier"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default PublishResourceModal;
