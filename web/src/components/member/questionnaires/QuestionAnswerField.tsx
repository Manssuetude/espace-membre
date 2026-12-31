import FormInput from "../../FormInput";
import {
  DateAnswer,
  MultipleChoiceAnswer,
  NumberAnswer,
  QuestionnaireAnswerPayload,
  QuestionnaireQuestion,
  RatingAnswer,
  SingleChoiceAnswer,
  TextAnswer,
} from "../../../types/questionnaire";

interface QuestionAnswerFieldProps {
  question: QuestionnaireQuestion;
  answer: QuestionnaireAnswerPayload | undefined;
  canEdit: boolean;
  onChange: (type: string, value: string | string[] | number) => void;
  onToggle: (optionId: string) => void;
}

/** The answer field of one question, by its type. */
const QuestionAnswerField = ({ question, answer, canEdit, onChange, onToggle }: QuestionAnswerFieldProps) => (
  <>
    {question.type === "single_choice" && question.options && (
      <div className="space-y-3">
        {question.options
          .sort((a, b) => (a.orderIndex || 0) - (b.orderIndex || 0))
          .map((option) => {
            const isSelected = (answer as SingleChoiceAnswer | undefined)?.answer?.optionId === option.id;
            return (
              <div
                key={option.id}
                onClick={() => onChange("single_choice", option.id)}
                className={`p-4 rounded-xl border-2 cursor-pointer transition-all ${
                  isSelected
                    ? "border-primary bg-primary/10"
                    : "border-gray-200 hover:border-primary/50 hover:bg-gray-50"
                }`}
              >
                <div className="flex items-center">
                  <div
                    className={`w-5 h-5 rounded-full border-2 mr-3 flex items-center justify-center ${
                      isSelected ? "border-primary bg-primary" : "border-gray-300"
                    }`}
                  >
                    {isSelected && <div className="w-3 h-3 rounded-full bg-white"></div>}
                  </div>
                  <span className="text-gray-900 font-medium">{option.label}</span>
                </div>
              </div>
            );
          })}
      </div>
    )}

    {question.type === "multiple_choice" && question.options && (
      <div className="space-y-3">
        {question.options
          .sort((a, b) => (a.orderIndex || 0) - (b.orderIndex || 0))
          .map((option) => {
            const selectedOptionIds = (answer as MultipleChoiceAnswer | undefined)?.answer?.optionIds || [];
            const isSelected = selectedOptionIds.includes(option.id);
            return (
              <div
                key={option.id}
                onClick={() => onToggle(option.id)}
                className={`p-4 rounded-xl border-2 cursor-pointer transition-all ${
                  isSelected
                    ? "border-primary bg-primary/10"
                    : "border-gray-200 hover:border-primary/50 hover:bg-gray-50"
                }`}
              >
                <div className="flex items-center">
                  <div
                    className={`w-5 h-5 rounded border-2 mr-3 flex items-center justify-center ${
                      isSelected ? "border-primary bg-primary" : "border-gray-300"
                    }`}
                  >
                    {isSelected && <i className="fa-solid fa-check text-white text-xs"></i>}
                  </div>
                  <span className="text-gray-900 font-medium">{option.label}</span>
                </div>
              </div>
            );
          })}
      </div>
    )}

    {question.type === "text" && (
      <FormInput
        label=""
        type="textarea"
        value={(answer as TextAnswer | undefined)?.answer?.text || ""}
        onChange={(e) => onChange("text", e.target.value)}
        placeholder="Votre réponse..."
        rows={5}
        readOnly={!canEdit}
      />
    )}

    {question.type === "rating" && (
      <div className="flex items-center space-x-2">
        {[1, 2, 3, 4, 5].map((rating) => {
          const currentRating = (answer as RatingAnswer | undefined)?.answer?.rating;
          const isSelected = currentRating === rating;
          return (
            <button
              key={rating}
              onClick={() => onChange("rating", rating)}
              className={`w-12 h-12 rounded-lg border-2 font-semibold transition-all ${
                isSelected
                  ? "border-primary bg-primary text-white"
                  : "border-gray-300 text-gray-600 hover:border-primary/50"
              }`}
              disabled={!canEdit}
            >
              {rating}
            </button>
          );
        })}
      </div>
    )}

    {question.type === "number" && (
      <FormInput
        label=""
        type="number"
        value={String((answer as NumberAnswer | undefined)?.answer?.number ?? "")}
        onChange={(e) => onChange("number", parseFloat(e.target.value) || 0)}
        placeholder="Entrez un nombre"
        readOnly={!canEdit}
      />
    )}

    {question.type === "date" && (
      <FormInput
        label=""
        type="date"
        value={(answer as DateAnswer | undefined)?.answer?.date || ""}
        onChange={(e) => onChange("date", e.target.value)}
        readOnly={!canEdit}
      />
    )}
  </>
);

export default QuestionAnswerField;
