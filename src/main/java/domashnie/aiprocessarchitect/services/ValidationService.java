package domashnie.aiprocessarchitect.services;

import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.HashSet;
import java.util.Map;

import org.springframework.stereotype.Service;

import domashnie.aiprocessarchitect.dto.ValidationResponse;
import tools.jackson.databind.JsonNode;

@Service
public class ValidationService {
    public ValidationResponse validate(JsonNode process){
        List<String> errors = new ArrayList<>();
        if (process!=null && process.isObject()==true) {
            if(process.get("process_id")==null || !process.get("process_id").isString() || process.get("process_id").asString().isEmpty()){
                errors.add("Неверно заполненный id процесса");
            }
            if(process.get("name")==null || !process.get("name").isString() || process.get("name").asString().isEmpty()){
                errors.add("Неверно заполненное имя процесса");
            }
            if(process.get("monthly_volume")==null || !process.get("monthly_volume").isInt() || process.get("monthly_volume").intValue() < 1){
                errors.add("Неверно заполненное количество операций");
            }
            if(process.get("hourly_cost_rub")==null || !process.get("hourly_cost_rub").isNumber() || process.get("hourly_cost_rub").doubleValue() < 0){
                errors.add("Неверно заполненная стоимость часа работы");
            }

            JsonNode steps = process.get("steps");

            if(steps==null || !steps.isArray()){
                errors.add("Неверно заполненный список этапов");
            }
            else{
                if(steps.size()<1 || steps.size()>30){
                    errors.add("Неверное количество этапов, должно быть от 1 до 30");
                }

                Set<String> stepIds = new HashSet<>();

                for(int i=0; i<steps.size(); i++){
                    JsonNode step = steps.get(i);

                    if(step==null || !step.isObject()){
                        errors.add("Неверно заполненный этап " + i);
                        continue;
                    }

                    JsonNode stepId = step.get("step_id");

                    if(stepId==null || !stepId.isString() || stepId.asString().isEmpty()){
                        errors.add("Неверно заполненный id этапа " + i);
                    }
                    else if(!stepIds.add(stepId.asString())){
                        errors.add("Повторяющийся id этапа " + i);
                    }

                    if(step.get("name")==null || !step.get("name").isString() || step.get("name").asString().isEmpty()){
                        errors.add("Неверно заполненное имя этапа " + i);
                    }

                    if(step.get("role")==null || !step.get("role").isString() || step.get("role").asString().isEmpty()){
                        errors.add("Неверно заполненная роль этапа " + i);
                    }

                    JsonNode actionType = step.get("action_type");

                    if(actionType==null || !actionType.isString() ||
                        !Set.of("data_entry", "document_analysis", "rule_check",
                                "data_lookup", "expert_judgment", "approval",
                                "notification", "reporting", "other").contains(actionType.asString())){
                        errors.add("Неверно заполненный тип действия этапа " + i);
                    }

                    if(step.get("processing_min")==null || !step.get("processing_min").isNumber() || step.get("processing_min").doubleValue()<0){
                        errors.add("Неверно заполненное время обработки этапа " + i);
                    }

                    if(step.get("waiting_min")==null || !step.get("waiting_min").isNumber() || step.get("waiting_min").doubleValue()<0){
                        errors.add("Неверно заполненное время ожидания этапа " + i);
                    }

                    JsonNode automationPolicy = step.get("automation_policy");

                    if(automationPolicy==null || !automationPolicy.isString() ||
                        !Set.of("allow", "human_review", "manual_only").contains(automationPolicy.asString())){
                        errors.add("Неверно заполненная политика автоматизации этапа " + i);
                    }

                    JsonNode nextSteps = step.get("next_steps");

                    if(nextSteps==null || !nextSteps.isArray()){
                        errors.add("Неверно заполненный список следующих этапов для этапа " + i);
                    }
                    else{
                        Set<String> nextIds = new HashSet<>();

                        for(JsonNode next : nextSteps){
                            if(next==null || !next.isString() || next.asString().isEmpty()){
                                errors.add("Неверно заполненный id следующего этапа у этапа " + i);
                            }
                            else if(!nextIds.add(next.asString())){
                                errors.add("Повторяющийся id следующего этапа у этапа " + i);
                            }
                        }
                    }

                    JsonNode errorRate = step.get("error_rate");

                    if(errorRate!=null && (!errorRate.isNumber() || errorRate.doubleValue()<0 || errorRate.doubleValue()>1)){
                        errors.add("Неверно заполненная вероятность ошибки этапа " + i);
                    }

                    JsonNode description = step.get("description");

                    if(description!=null && !description.isString()){
                        errors.add("Неверно заполненное описание этапа " + i);
                    }

                    for(Map.Entry<String,JsonNode> field : step.properties()){
                        if(!Set.of("step_id", "name", "role", "action_type",
                                "processing_min", "waiting_min", "automation_policy",
                                "next_steps", "error_rate", "description").contains(field.getKey())){
                            errors.add("Лишнее поле " + field.getKey() + " в этапе " + i);
                        }
                    }
                }

                for(int i=0; i<steps.size(); i++){
                    JsonNode step = steps.get(i);

                    if(step==null || !step.isObject()){
                        continue;
                    }

                    JsonNode nextSteps = step.get("next_steps");

                    if (nextSteps == null || !nextSteps.isArray()) {
                        continue;
                    }

                    for (JsonNode next : nextSteps) {
                        if (next.isString() && !next.asString().isEmpty() && !stepIds.contains(next.asString())) {
                            errors.add("Этап " + i + " ссылается на несуществующий этап: " + next.asString());
                        }
                    }

                    if (i == steps.size() - 1) {
                        if (!nextSteps.isEmpty()) {
                            errors.add("У последнего этапа поле next_steps должно быть пустым");
                        }
                        continue;
                    }

                    if (nextSteps.size() != 1) {
                        errors.add("Этап на позиции " + (i + 1) + " должен иметь ровно одну ссылку в next_steps");
                        continue;
                    }

                    JsonNode expectedNextId = steps.get(i + 1).path("step_id");
                    JsonNode actualNextId = nextSteps.get(0);
                    if (expectedNextId.isString() && !expectedNextId.asString().isEmpty()
                            && actualNextId.isString() && stepIds.contains(actualNextId.asString())
                            && !expectedNextId.equals(actualNextId)) {
                        errors.add("Этап на позиции " + (i + 1) + " должен вести к следующему этапу "
                                + expectedNextId.asString());
                    }
                }
            }
        }
        else{
            return new ValidationResponse(false,List.of("JSON должен быть объектом"));
            }
        if (errors.size()==0) {
            return new ValidationResponse(true,errors);
        }
        else{
            return new ValidationResponse(false,errors);
        }
    }
}