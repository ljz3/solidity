/*
	This file is part of solidity.

	solidity is free software: you can redistribute it and/or modify
	it under the terms of the GNU General Public License as published by
	the Free Software Foundation, either version 3 of the License, or
	(at your option) any later version.

	solidity is distributed in the hope that it will be useful,
	but WITHOUT ANY WARRANTY; without even the implied warranty of
	MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
	GNU General Public License for more details.

	You should have received a copy of the GNU General Public License
	along with solidity.  If not, see <http://www.gnu.org/licenses/>.
*/
// SPDX-License-Identifier: GPL-3.0

#include <tools/verification/VerificationTool.h>

#include <libsolutil/JSON.h>

#include <boost/algorithm/string.hpp>
#include <boost/filesystem.hpp>

#include <algorithm>
#include <iostream>
#include <optional>
#include <set>
#include <stdexcept>

using namespace solidity;
using namespace solidity::tools::verification;
namespace fs = boost::filesystem;

namespace
{

void usage()
{
	std::cout <<
		"Usage: invariant-verifier <command> [options]\n"
		"\n"
		"Commands:\n"
		"  registry-json       Load, validate, classify, and print the registry.\n"
		"  list                Print invariant summaries.\n"
		"  show <id>           Print one registry record.\n"
		"  strategy <id>       Print one strategy record.\n"
		"  launch-symbolic     Record symbolic-first attempts for --ids.\n"
		"  launch-fuzz         Record fuzz fallback scheduling for --ids.\n"
		"  artifacts           Print artifact listing for a fresh run.\n"
		"  progress            Print a fresh aggregate progress report.\n"
		"  mcp-schema          Print MCP tool schemas.\n"
		"\n"
		"Options:\n"
		"  --verification-dir <path>  Defaults to ./verification\n"
		"  --cmake <path>             Defaults to ./CMakeLists.txt\n"
		"  --artifact-root <path>     Defaults to ./.invariant-runs\n"
		"  --ids <id,id,...>          Invariant IDs for launch commands\n"
		"  --format <json|markdown>   Progress output format\n"
		"  --kind <kind>              Artifact kind: logs, queries, counterexamples, coverage, reports, all\n";
}

std::optional<std::string> optionValue(std::vector<std::string> const& _args, std::string const& _name)
{
	for (size_t i = 0; i < _args.size(); ++i)
		if (_args[i] == _name)
		{
			if (i + 1 >= _args.size())
				throw std::runtime_error("Missing value for " + _name);
			return _args[i + 1];
		}
	return std::nullopt;
}

std::vector<std::string> idsFromOption(std::vector<std::string> const& _args)
{
	auto ids = optionValue(_args, "--ids");
	if (!ids)
		throw std::runtime_error("--ids is required.");
	std::vector<std::string> result;
	boost::split(result, *ids, boost::is_any_of(","));
	for (auto& id: result)
		boost::algorithm::trim(id);
	result.erase(std::remove(result.begin(), result.end(), ""), result.end());
	return result;
}

VerificationRun makeRun(std::vector<std::string> const& _args)
{
	fs::path verificationDir = optionValue(_args, "--verification-dir").value_or("verification");
	fs::path cmakeFile = optionValue(_args, "--cmake").value_or("CMakeLists.txt");
	fs::path artifactRoot = optionValue(_args, "--artifact-root").value_or(".invariant-runs");
	auto registry = loadRegistry(verificationDir);
	auto strategies = classifyRegistry(registry);
	return VerificationRun(std::move(registry), std::move(strategies), detectSolidityVersion(cmakeFile), artifactRoot);
}

Json runEnvelope(VerificationRun const& _run)
{
	Json result;
	result["run_id"] = _run.runId();
	result["registry_hash"] = _run.registryHashValue();
	result["solidity_version"] = _run.solidityVersion();
	result["backend_version"] = "verification-tool/1";
	return result;
}

void printJson(Json const& _json)
{
	std::cout << util::jsonPrettyPrint(_json) << std::endl;
}

Json invariantSummary(VerificationRun const& _run, Invariant const& _invariant)
{
	auto const& strategy = strategyById(_run.strategies(), _invariant.id);
	Json result;
	result["id"] = _invariant.id;
	result["title"] = _invariant.title;
	result["class"] = strategy.className;
	result["source_file"] = _invariant.sourceFile;
	result["status"] = toString(_run.status(_invariant.id));
	return result;
}

} // namespace

int main(int argc, char** argv)
{
	try
	{
		if (argc < 2 || std::string(argv[1]) == "--help" || std::string(argv[1]) == "-h")
		{
			usage();
			return argc < 2 ? 1 : 0;
		}

		std::string command = argv[1];
		std::vector<std::string> args(argv + 2, argv + argc);

		if (command == "mcp-schema")
		{
			printJson(mcpToolSchemas());
			return 0;
		}

		auto run = makeRun(args);

		if (command == "registry-json")
		{
			Json result = runEnvelope(run);
			result["invariants"] = Json::array();
			for (auto const& invariant: run.registry())
				result["invariants"].push_back(toJson(invariant));
			result["strategies"] = Json::array();
			for (auto const& strategy: run.strategies())
				result["strategies"].push_back(toJson(strategy));
			printJson(result);
			return 0;
		}

		if (command == "list")
		{
			Json result = runEnvelope(run);
			result["invariants"] = Json::array();
			for (auto const& invariant: run.registry())
				result["invariants"].push_back(invariantSummary(run, invariant));
			printJson(result);
			return 0;
		}

		if (command == "show")
		{
			if (args.empty())
				throw std::runtime_error("show requires an invariant ID.");
			Json result = runEnvelope(run);
			result["invariant"] = toJson(run.invariantById(args.front()));
			printJson(result);
			return 0;
		}

		if (command == "strategy")
		{
			if (args.empty())
				throw std::runtime_error("strategy requires an invariant ID.");
			Json result = runEnvelope(run);
			result["strategy"] = toJson(strategyById(run.strategies(), args.front()));
			printJson(result);
			return 0;
		}

		if (command == "launch-symbolic")
		{
			Json result = runEnvelope(run);
			result["job"] = toJson(run.launchSymbolicJob(idsFromOption(args)));
			printJson(result);
			return 0;
		}

		if (command == "launch-fuzz")
		{
			Json result = runEnvelope(run);
			std::string corpus = optionValue(args, "--corpus").value_or("");
			result["job"] = toJson(run.launchFuzzJob(idsFromOption(args), 0, 0, 0, corpus));
			printJson(result);
			return 0;
		}

		if (command == "artifacts")
		{
			printJson(run.artifactListing(optionValue(args, "--kind").value_or("all")));
			return 0;
		}

		if (command == "progress")
		{
			std::string format = optionValue(args, "--format").value_or("json");
			if (format == "json")
				printJson(run.progressReportJson());
			else if (format == "markdown")
				std::cout << run.progressReportMarkdown();
			else
				throw std::runtime_error("Unknown progress format: " + format);
			return 0;
		}

		throw std::runtime_error("Unknown command: " + command);
	}
	catch (std::exception const& exception)
	{
		std::cerr << "invariant-verifier: " << exception.what() << std::endl;
		return 1;
	}
}
