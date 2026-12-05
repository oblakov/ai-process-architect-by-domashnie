package domashnie.aiprocessarchitect.dto;

public record CalculationResponse(
    double activeMinutes,
    double waitingMinutes,
    double fullTime,
    double hourMonth,
    double moneyMonth){}
    

