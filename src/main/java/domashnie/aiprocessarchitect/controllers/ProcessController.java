package domashnie.aiprocessarchitect.controllers;

import java.util.Map;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.JsonNode;

import domashnie.aiprocessarchitect.dto.CalculationResponse;
import domashnie.aiprocessarchitect.dto.ValidationResponse;
import domashnie.aiprocessarchitect.services.AIAnalysisService;
import domashnie.aiprocessarchitect.services.CalculationService;
import domashnie.aiprocessarchitect.services.ValidationService;
import domashnie.aiprocessarchitect.services.ToBeService;

@RestController
@RequestMapping("/api/processes")
public class ProcessController {

    private final ValidationService vs;
    private final CalculationService cs;
    private final AIAnalysisService aas;
    private final ToBeService tbs;

    public ProcessController(ValidationService vs, CalculationService cs,AIAnalysisService aas, ToBeService tbs){
        this.vs = vs;
        this.cs = cs;
        this.aas=aas;
        this.tbs=tbs;
    }

    @PostMapping("/validate")
    public ValidationResponse validateProcess(
            @RequestBody JsonNode process
    ) {
        var result = vs.validate(process);
        return result;
    }

    @PostMapping("/calculate")
    public ResponseEntity<?> calculateProcess(
            @RequestBody JsonNode process
    ) {
        ValidationResponse validation = vs.validate(process);

        if(!validation.valid()){
            return ResponseEntity.badRequest().body(validation);
        }

        CalculationResponse result = cs.calculate(process);
        return ResponseEntity.ok(result);
    }
   @PostMapping("/AIAnalysis")
public ResponseEntity<?> ess(@RequestBody JsonNode process) {

    ValidationResponse validation = vs.validate(process);

    if (!validation.valid()) {
        return ResponseEntity.badRequest().body(validation);
    }

    CalculationResponse result = cs.calculate(process);

    String analysis = aas.analyze(process, result);

    JsonMapper mapper = new JsonMapper();
    JsonNode aiResult = mapper.readTree(analysis);

    JsonNode toBe = tbs.createToBe(process, aiResult);

    return ResponseEntity.ok(Map.of(
    "to_be", toBe,
    "recommendations", aiResult
));
}
}

