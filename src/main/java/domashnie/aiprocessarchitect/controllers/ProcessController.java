package domashnie.aiprocessarchitect.controllers;


import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import tools.jackson.databind.JsonNode;

@RestController
@RequestMapping("/api/processes")
public class ProcessController {

    @PostMapping("/validate")
    public String validateProcess(
            @RequestBody JsonNode process
    ) {
        return "Validation successful";
    }
}