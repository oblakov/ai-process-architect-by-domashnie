package domashnie.aiprocessarchitect.controllers;


import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import domashnie.aiprocessarchitect.dto.ValidationResponse;
import domashnie.aiprocessarchitect.services.ValidationService;
import tools.jackson.databind.JsonNode;

@RestController
@RequestMapping("/api/processes")
public class ProcessController {

    @PostMapping("/validate")
    public ValidationResponse validateProcess(
            @RequestBody JsonNode process
    ) {
         ValidationService vs = new  ValidationService();
        var result =vs.validate(process);
        return result;
    }
}