package domashnie.aiprocessarchitect.services;

import org.springframework.stereotype.Service;

import domashnie.aiprocessarchitect.dto.CalculationResponse;
import tools.jackson.databind.JsonNode;

@Service
public class CalculationService {

    public CalculationResponse calculate(JsonNode process){

        JsonNode steps = process.get("steps");
        int monthlyVolume= process.get("monthly_volume").intValue();
        double hourlyCostRub= process.get("hourly_cost_rub").doubleValue();

        double activeMinutes = 0;
        double waitingMinutes = 0;
        for (JsonNode step : steps) {
            activeMinutes+=step.get("processing_min").doubleValue();
            waitingMinutes+=step.get("waiting_min").doubleValue();
        }
        double fullTime=activeMinutes+waitingMinutes;
        double hourMonth=activeMinutes*monthlyVolume/60;
        double moneyMonth=hourMonth*hourlyCostRub;
        return new CalculationResponse(activeMinutes,waitingMinutes,fullTime,hourMonth,moneyMonth);
    }
}
