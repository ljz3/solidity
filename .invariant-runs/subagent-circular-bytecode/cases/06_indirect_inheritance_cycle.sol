contract Root {
    function leafCode() public pure returns (bytes memory) {
        return type(Leaf).creationCode;
    }
}

contract Mid is Root {}

contract Leaf is Mid {
    function rootCode() public pure returns (bytes memory) {
        return type(Root).creationCode;
    }
}
