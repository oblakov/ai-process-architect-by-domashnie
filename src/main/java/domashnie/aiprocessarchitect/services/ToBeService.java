
package domashnie.aiprocessarchitect.services;

import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

import java.util.HashSet;
import java.util.Set;

@Service
public class ToBeService {

    private static final Set<String> TECHNOLOGIES = Set.of(
            "manual", "none", "rpa", "rules_api",
            "classic_ml", "ocr_llm_human_review",
            "llm_assistant", "template_automation"
    );

    private static final Set<String> SCENARIO_FIELDS = Set.of(
            "scenario_id", "process_id", "name", "note",
            "comparison_context", "step_overrides"
    );

    private static final Set<String> OVERRIDE_FIELDS = Set.of(
            "step_id", "technology", "rationale",
            "processing_min", "processing_factor",
            "waiting_min", "waiting_factor",
            "processing_assumption", "waiting_assumption",
            "human_control"
    );

    public JsonNode createToBe(JsonNode asIs, JsonNode scenario) {

        checkObject(asIs, "As-Is");
        checkObject(scenario, "Сценарий");
        checkFields(scenario, SCENARIO_FIELDS);

        requireText(scenario, "scenario_id");
        requireText(scenario, "name");

        if (scenario.has("note")
                && !scenario.get("note").isString()) {
            throw new IllegalArgumentException("Некорректное поле note");
        }

        if (!requireText(asIs, "process_id")
                .equals(requireText(scenario, "process_id"))) {
            throw new IllegalArgumentException("process_id не совпадают");
        }

        checkContext(scenario);

        JsonNode originalSteps = asIs.get("steps");
        JsonNode overrides = scenario.get("step_overrides");

        if (originalSteps == null || !originalSteps.isArray()
                || overrides == null || !overrides.isArray()) {
            throw new IllegalArgumentException(
                    "Отсутствуют steps или step_overrides"
            );
        }

        ObjectNode toBe = (ObjectNode) asIs.deepCopy();
        JsonNode newSteps = toBe.get("steps");

        Set<String> usedIds = new HashSet<>();

        for (JsonNode change : overrides) {

            checkObject(change, "Изменение этапа");
            checkFields(change, OVERRIDE_FIELDS);

            String stepId = requireText(change, "step_id");
            String technology = requireText(change, "technology");

            requireText(change, "rationale");

            if (!usedIds.add(stepId)) {
                throw new IllegalArgumentException(
                        "Повторяется этап: " + stepId
                );
            }

            if (!TECHNOLOGIES.contains(technology)) {
                throw new IllegalArgumentException(
                        "Недопустимая технология: " + technology
                );
            }

            for (String field : Set.of(
                    "human_control",
                    "processing_assumption",
                    "waiting_assumption"
            )) {
                if (change.has(field)) {
                    requireText(change, field);
                }
            }

            int index = -1;

            for (int i = 0; i < originalSteps.size(); i++) {
                if (stepId.equals(
                        originalSteps.get(i).get("step_id").asString()
                )) {
                    index = i;
                    break;
                }
            }

            if (index == -1) {
                throw new IllegalArgumentException(
                        "Неизвестный этап: " + stepId
                );
            }

            JsonNode original = originalSteps.get(index);
            String policy = original.get("automation_policy").asString();

            boolean automated = !technology.equals("manual")
                    && !technology.equals("none");

            if (policy.equals("manual_only") && automated) {
                throw new IllegalArgumentException(
                        "Автоматизация запрещена для " + stepId
                );
            }

            if (policy.equals("human_review") && automated
                    && !change.has("human_control")) {
                throw new IllegalArgumentException(
                        "Для " + stepId + " требуется human_control"
                );
            }

            double processing = calculateTime(
                    original, change, "processing"
            );

            double waiting = calculateTime(
                    original, change, "waiting"
            );

            if (policy.equals("manual_only")
                    && processing < original.get("processing_min").doubleValue()) {
                throw new IllegalArgumentException(
                        "Нельзя сокращать активное время " + stepId
                );
            }

            ObjectNode target = (ObjectNode) newSteps.get(index);

            target.put("processing_min", processing);
            target.put("waiting_min", waiting);
        }

        return toBe;
    }

    private double calculateTime(
            JsonNode original,
            JsonNode change,
            String prefix
    ) {

        String minField = prefix + "_min";
        String factorField = prefix + "_factor";
        String assumptionField = prefix + "_assumption";

        boolean hasMin = change.has(minField);
        boolean hasFactor = change.has(factorField);

        if (hasMin && hasFactor) {
            throw new IllegalArgumentException(
                    "Нельзя указать одновременно "
                    + minField + " и " + factorField
            );
        }

        double originalTime = original.get(minField).doubleValue();

        if (!hasMin && !hasFactor) {
            return originalTime;
        }

        requireText(change, assumptionField);

        JsonNode value = change.get(
                hasMin ? minField : factorField
        );

        if (!value.isNumber()
                || !Double.isFinite(value.doubleValue())
                || value.doubleValue() < 0) {
            throw new IllegalArgumentException(
                    "Некорректное значение " + prefix
            );
        }

        double newTime = hasMin
                ? value.doubleValue()
                : originalTime * value.doubleValue();

        if (!Double.isFinite(newTime)) {
            throw new IllegalArgumentException(
                    "Некорректный результат расчёта " + prefix
            );
        }

        return newTime;
    }

    private void checkContext(JsonNode scenario) {

        if (!scenario.has("comparison_context")) {
            return;
        }

        JsonNode context = scenario.get("comparison_context");

        checkObject(context, "comparison_context");

        checkFields(context, Set.of(
                "monthly_volume", "hourly_cost_rub"
        ));

        if (context.has("monthly_volume")) {
            JsonNode value = context.get("monthly_volume");

            if (!value.isIntegralNumber() || value.longValue() < 1) {
                throw new IllegalArgumentException(
                        "Некорректный monthly_volume"
                );
            }
        }

        if (context.has("hourly_cost_rub")) {
            JsonNode value = context.get("hourly_cost_rub");

            if (!value.isNumber()
                    || !Double.isFinite(value.doubleValue())
                    || value.doubleValue() < 0) {
                throw new IllegalArgumentException(
                        "Некорректный hourly_cost_rub"
                );
            }
        }
    }

    private void checkObject(JsonNode node, String name) {
        if (node == null || !node.isObject()) {
            throw new IllegalArgumentException(
                    name + " должен быть JSON-объектом"
            );
        }
    }

    private void checkFields(JsonNode node, Set<String> allowed) {
        for (var entry : node.properties()) {
            if (!allowed.contains(entry.getKey())) {
                throw new IllegalArgumentException(
                        "Недопустимое поле: " + entry.getKey()
                );
            }
        }
    }

    private String requireText(JsonNode node, String field) {

        JsonNode value = node.get(field);

        if (value == null || !value.isString()
                || value.asString().isBlank()) {
            throw new IllegalArgumentException(
                    "Отсутствует или некорректно поле: " + field
            );
        }

        return value.asString();
    }
}
