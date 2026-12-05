package domashnie.aiprocessarchitect.services;

import java.util.ArrayList;
import java.util.List;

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
                errors.add("Неверно заполненное количество процессов");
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