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
#include <atomic>
#include <csignal>
#include <iostream>
#include <limits>
#include <optional>
#include <set>
#include <stdexcept>

using namespace solidity;
using namespace solidity::tools::verification;
namespace fs = boost::filesystem;

namespace
{

std::atomic_bool g_stopRequested = false;

void handleSignal(int)
{
	g_stopRequested = true;
}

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
		"  test                Run executable invariant property tests.\n"
		"  artifacts           Print artifact listing for a fresh run.\n"
		"  progress            Print a fresh aggregate progress report.\n"
		"  mcp-schema          Print MCP tool schemas.\n"
		"\n"
		"Options:\n"
		"  --verification-dir <path>  Defaults to ./verification\n"
		"  --cmake <path>             Defaults to ./CMakeLists.txt\n"
		"  --artifact-root <path>     Defaults to ./.invariant-runs\n"
		"  --ids <id,id,...>          Invariant IDs for launch commands\n"
		"  --classes <name,...>       Invariant strategy classes for test\n"
		"  --seed <n>                 User seed mixed into generated cases\n"
		"  --iterations <n>           Test cases per invariant per legal settings point\n"
		"  --seconds <n>              Run tests until the time budget expires\n"
		"  --smoke                    One generated case per invariant per legal settings point\n"
		"  --vm <path>                Runtime VM path, or set ETH_EVMONE\n"
		"  --include-known-true-positives\n"
		"                             Include patched-out true positives in test selection\n"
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

std::vector<std::string> csvOption(std::vector<std::string> const& _args, std::string const& _name)
{
	std::vector<std::string> result;
	auto value = optionValue(_args, _name);
	if (!value)
		return result;
	boost::split(result, *value, boost::is_any_of(","));
	for (auto& item: result)
		boost::algorithm::trim(item);
	result.erase(std::remove(result.begin(), result.end(), ""), result.end());
	return result;
}

uint64_t unsignedOption(std::vector<std::string> const& _args, std::string const& _name, uint64_t _default)
{
	auto value = optionValue(_args, _name);
	if (!value)
		return _default;
	size_t processed = 0;
	uint64_t parsed = std::stoull(*value, &processed, 10);
	if (processed != value->size())
		throw std::runtime_error("Invalid integer for " + _name + ": " + *value);
	return parsed;
}

bool hasFlag(std::vector<std::string> const& _args, std::string const& _name)
{
	return std::find(_args.begin(), _args.end(), _name) != _args.end();
}

std::vector<std::string> idsFromOption(std::vector<std::string> const& _args)
{
	auto result = csvOption(_args, "--ids");
	if (result.empty())
		throw std::runtime_error("--ids is required.");
	return result;
}

InvariantTestOptions testOptionsFromArgs(std::vector<std::string> const& _args)
{
	InvariantTestOptions options;
	auto ids = csvOption(_args, "--ids");
	options.ids = std::set<std::string>(ids.begin(), ids.end());
	auto classes = csvOption(_args, "--classes");
	options.classes = std::set<std::string>(classes.begin(), classes.end());
	options.seed = unsignedOption(_args, "--seed", 0);

	bool const smoke = hasFlag(_args, "--smoke");
	bool const hasIterations = optionValue(_args, "--iterations").has_value();
	bool const hasSeconds = optionValue(_args, "--seconds").has_value();
	size_t const modeCount = (smoke ? 1 : 0) + (hasIterations ? 1 : 0) + (hasSeconds ? 1 : 0);
	if (modeCount > 1)
		throw std::runtime_error("Use only one of --iterations, --seconds, or --smoke.");

	options.smoke = smoke;
	if (hasIterations)
	{
		uint64_t iterations = unsignedOption(_args, "--iterations", 0);
		if (iterations == 0)
			throw std::runtime_error("--iterations must be greater than zero.");
		options.iterations = iterations;
	}
	if (hasSeconds)
	{
		uint64_t seconds = unsignedOption(_args, "--seconds", 0);
		if (seconds == 0 || seconds > std::numeric_limits<uint32_t>::max())
			throw std::runtime_error("--seconds must be in the range 1.." + std::to_string(std::numeric_limits<uint32_t>::max()) + ".");
		options.seconds = static_cast<uint32_t>(seconds);
	}

	if (auto vm = optionValue(_args, "--vm"))
		options.vmPath = *vm;
	options.includeKnownTruePositives = hasFlag(_args, "--include-known-true-positives");
	options.continuous = modeCount == 0;
	options.stopRequested = [] { return g_stopRequested.load(); };
	return options;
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
		std::signal(SIGINT, handleSignal);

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

		if (command == "test")
		{
			auto report = run.runInvariantTests(testOptionsFromArgs(args));
			printJson(toJson(report));
			return report.failedCases == 0 ? 0 : 2;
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
