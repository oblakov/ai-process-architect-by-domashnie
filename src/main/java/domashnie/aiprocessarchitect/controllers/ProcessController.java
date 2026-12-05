package domashnie.aiprocessarchitect.controllers;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import domashnie.aiprocessarchitect.dto.CalculationResponse;
import domashnie.aiprocessarchitect.dto.ValidationResponse;
import domashnie.aiprocessarchitect.services.CalculationService;
import domashnie.aiprocessarchitect.services.ValidationService;
import tools.jackson.databind.JsonNode;

@RestController
@RequestMapping("/api/processes")
public class ProcessController {

    private final ValidationService vs;
    private final CalculationService cs;

    public ProcessController(ValidationService vs, CalculationService cs){
        this.vs = vs;
        this.cs = cs;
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
}