contract Base {
    function leftCode() public pure returns (bytes memory) {
        return type(Left).creationCode;
    }
}

contract Left is Base {}

contract Right is Base {
    function baseCode() public pure returns (bytes memory) {
        return type(Base).creationCode;
    }
}
