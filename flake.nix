{
  description = "llm CLI tool with nix-ai-tools plugin integration";

  inputs = {
    # 1. Standard Nixpkgs for common packages.
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-25.05";

    # 2. The nix-ai-tools flake to access the agent runtimes
    # We pin it to the main branch for current stability
    nix-ai-tools.url = "github:numtide/nix-ai-tools/main";
  };

  outputs =
    {
      self,
      nixpkgs,
      nix-ai-tools,
      ...
    }:
    let
      # Define the supported systems
      supportedSystems = [
        "x86_64-linux"
        "aarch64-linux"
        "x86_64-darwin"
        "aarch64-darwin"
      ];

      # Helper function to generate attrs for each system
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;

      # Helper to get pkgs for a system
      pkgsFor = system: import nixpkgs { inherit system; };

    in
    {
      devShells = forAllSystems (
        system:
        let
          pkgs = pkgsFor system;

          # Define the custom LLM Python plugin package
          llmNixAgentsPlugin = pkgs.python313Packages.buildPythonPackage {
            pname = "llm-nix-agents";
            version = "0.1.0";
            src = self;

            propagatedBuildInputs = [
              pkgs.python313Packages.llm
            ];

            format = "pyproject";
          };

          # Combine the main 'llm' package with our custom plugin
          llmWithPlugin = pkgs.python313.withPackages (ps: [
            ps.llm
            llmNixAgentsPlugin
          ]);

          # Optional: List specific nix-ai-tools agents for discoverability in the shell
          agents = with nix-ai-tools.packages.${system}; [
            claude-code
            gemini-cli
            opencode
          ];

        in
        {
          default = pkgs.mkShell {
            packages = [
              pkgs.nodejs_24
              llmWithPlugin
              pkgs.nix
            ]
            ++ agents;

            shellHook = ''
              echo "✅ LLM CLI with nix-ai-tools integration is ready!"
              echo ""
              echo "Agent mode (full passthrough):"
              echo "  llm -a gemini --help"
              echo "  llm --agent-cli claude --version"
              echo ""
              echo "Model mode (llm integration):"
              echo "  llm -m gemini 'Your prompt'"
              echo "  llm -m claude 'Your prompt'"
              echo ""
              echo "List agents: llm -a --list"
            '';
          };
        }
      );

      packages = forAllSystems (
        system:
        let
          pkgs = pkgsFor system;

          llmNixAgentsPlugin = pkgs.python313Packages.buildPythonPackage {
            pname = "llm-nix-agents";
            version = "0.1.0";
            src = self;

            propagatedBuildInputs = [
              pkgs.python313Packages.llm
            ];

            format = "pyproject";
          };

          llmWithPlugin = pkgs.python313.withPackages (ps: [
            ps.llm
            llmNixAgentsPlugin
          ]);

        in
        {
          default = llmWithPlugin;
        }
      );

      apps = forAllSystems (
        system:
        let
          pkgs = pkgsFor system;

          llmNixAgentsPlugin = pkgs.python313Packages.buildPythonPackage {
            pname = "llm-nix-agents";
            version = "0.1.0";
            src = self;

            propagatedBuildInputs = [
              pkgs.python313Packages.llm
            ];

            format = "pyproject";
          };

          llmWithPlugin = pkgs.python313.withPackages (ps: [
            ps.llm
            llmNixAgentsPlugin
          ]);

        in
        {
          llm = {
            type = "app";
            program = "${llmWithPlugin}/bin/llm";
          };
        }
      );
    };
}
